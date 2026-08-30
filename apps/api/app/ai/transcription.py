"""Transcription providers.

Interface::

    provider = resolve_transcription_provider(settings)
    result = provider.transcribe(wav_16k_mono_path, on_progress=cb)

``result`` is a normalized dict::

    {"provider": "vosk",
     "segments": [{"start": 0.0, "end": 3.2, "text": "…",
                   "words": [{"w": "…", "start": 0.0, "end": 0.4}, …]}]}

Providers:
- ``vosk``              local, offline, Apache-2.0 (default when the model exists)
- ``faster-whisper``    local, CTranslate2 (better quality; model auto-downloads)
- ``openai-compatible`` any /v1/audio/transcriptions endpoint (OpenAI, Groq,
                        local servers, …) — keys only ever read from env
- ``none``              explicit opt-out
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from ..config import Settings
from ..errors import ProviderUnavailableError, TranscriptionFailedError

# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------


class TranscriptionProvider:
    name = "base"

    def available(self) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def transcribe(self, wav_path: str, on_progress=None) -> dict:  # pragma: no cover
        raise NotImplementedError


def _merge_word_segments(raw_segments: list[dict], max_gap: float = 0.9,
                         max_dur: float = 8.0) -> list[dict]:
    """Merge provider segments into caption-sized chunks (≤ ~8s, gaps kept)."""
    out: list[dict] = []
    for seg in raw_segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        words = seg.get("words") or []
        start, end = float(seg.get("start", 0.0)), float(seg.get("end", 0.0))
        if not words:
            n_words = max(1, len(text.split()))
            step = (end - start) / n_words
            words = [{"w": w, "start": start + i * step, "end": start + (i + 1) * step}
                     for i, w in enumerate(text.split())]
        if out:
            last = out[-1]
            if start - last["end"] <= max_gap and last["end"] - last["start"] < max_dur:
                last["end"] = end
                last["text"] = (last["text"] + " " + text).strip()
                last["words"].extend(words)
                continue
        out.append({"start": start, "end": end, "text": text, "words": words})
    return out


# ---------------------------------------------------------------------------
# Vosk (local, offline)
# ---------------------------------------------------------------------------


class VoskProvider(TranscriptionProvider):
    name = "vosk"

    def __init__(self, model_path: str):
        import vosk  # noqa: PLC0415

        vosk.SetLogLevel(-1)
        self._vosk = vosk
        self._model = vosk.Model(model_path)

    def available(self) -> bool:
        try:
            import vosk  # noqa: F401, PLC0415

            return True
        except Exception:
            return False

    def transcribe(self, wav_path: str, on_progress=None) -> dict:
        import wave  # noqa: PLC0415

        try:
            wf = wave.open(wav_path, "rb")
            if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                raise ValueError("expected 16-bit mono wav")
            total = wf.getnframes()
            rec = self._vosk.KaldiRecognizer(self._model, wf.getframerate())
            rec.SetWords(True)  # word-level start/end timings
            read = 0
            chunk = wf.getframerate() * 2  # 2s of 16-bit mono
            while True:
                data = wf.readframes(chunk)
                if not data:
                    break
                rec.AcceptWaveform(data)
                read += len(data) // 2
                if on_progress and total:
                    on_progress(min(0.99, read / (total * 2)))
            final = json.loads(rec.FinalResult() or "{}")
            chunks = final.get("result", [])
            if not chunks and final.get("text"):
                # model gave text but no word timings — fall back to even split
                words = final["text"].split()
                dur = (total / wf.getframerate()) or 1.0
                step = dur / len(words)
                chunks = [{"text": w, "start": i * step, "end": (i + 1) * step}
                          for i, w in enumerate(words)]
            wf.close()
        except Exception as exc:
            raise TranscriptionFailedError(log=f"vosk: {exc}") from exc

        # vosk word list → pseudo-segments (merge into caption-sized chunks)
        segments: list[dict] = []
        for w in chunks:
            text = (w.get("word") or w.get("text") or "").strip()
            if not text:
                continue
            start, end = float(w.get("start", 0.0)), float(w.get("end", 0.0))
            if not segments or end - segments[-1]["end"] > 0.9:
                segments.append({"start": start, "end": end, "text": text, "words": []})
            else:
                segments[-1]["end"] = end
                segments[-1]["text"] += " " + text
            segments[-1]["words"].append({"w": text, "start": start, "end": end})
        segments = _merge_word_segments(segments)
        return {"provider": self.name, "segments": segments}


# ---------------------------------------------------------------------------
# faster-whisper (local, optional install)
# ---------------------------------------------------------------------------


class FasterWhisperProvider(TranscriptionProvider):
    name = "faster-whisper"

    def __init__(self, model_size: str = "base", device: str = "cpu"):
        from faster_whisper import WhisperModel  # noqa: PLC0415

        self._model = WhisperModel(model_size, device=device, compute_type="int8")

    def available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401, PLC0415

            return True
        except Exception:
            return False

    def transcribe(self, wav_path: str, on_progress=None) -> dict:
        try:
            segments_iter, info = self._model.transcribe(
                wav_path, word_timestamps=True, vad_filter=True
            )
            segments = []
            for seg in segments_iter:
                words = []
                for w in (seg.words or []):
                    words.append({"w": w.word.strip(), "start": w.start, "end": w.end})
                segments.append({
                    "start": seg.start, "end": seg.end,
                    "text": seg.text.strip(), "words": words,
                })
                if on_progress:
                    on_progress(min(0.99, seg.end / max(info.duration, 1.0)))
        except Exception as exc:
            raise TranscriptionFailedError(log=f"faster-whisper: {exc}") from exc
        return {"provider": self.name, "segments": _merge_word_segments(segments)}


# ---------------------------------------------------------------------------
# OpenAI-compatible API (optional; key from env only)
# ---------------------------------------------------------------------------


class OpenAICompatibleProvider(TranscriptionProvider):
    name = "openai-compatible"

    def __init__(self, base_url: str, api_key: str, model: str = "whisper-1"):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def available(self) -> bool:
        return bool(self.base_url and self.api_key)

    def transcribe(self, wav_path: str, on_progress=None) -> dict:
        try:
            with open(wav_path, "rb") as f:
                resp = httpx.post(
                    f"{self.base_url}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    files={"file": ("audio.wav", f, "audio/wav")},
                    data={
                        "model": self.model,
                        "response_format": "verbose_json",
                    },
                    timeout=1800,
                )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            raise TranscriptionFailedError(log=f"openai-compatible: {exc}") from exc
        segments = [
            {"start": s.get("start", 0.0), "end": s.get("end", 0.0),
             "text": (s.get("text") or "").strip(), "words": []}
            for s in (data.get("segments") or [])
        ]
        return {"provider": self.name, "segments": _merge_word_segments(segments)}


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------


def resolve_transcription_provider(settings: Settings) -> tuple[TranscriptionProvider | None, str]:
    """Return (provider, note). provider may be None when nothing is usable —
    the pipeline then continues without a transcript (with a user-facing note).
    """
    preferred = settings.transcription_provider.strip().lower()

    def try_vosk():
        model = Path(settings.vosk_model_path or (settings.models_dir / "vosk-model-small-en-us-0.15"))
        if model.is_dir():
            try:
                return VoskProvider(str(model)), ""
            except Exception as exc:
                return _note(None, f"vosk model failed to load ({exc})")
        return _note(None, "vosk model not found — run scripts/fetch-models.sh")

    def try_faster_whisper():
        if not FasterWhisperProvider().available():
            return _note(None, "faster-whisper not installed (pip install faster-whisper)")
        try:
            return FasterWhisperProvider(settings.transcription_model or "base"), ""
        except Exception as exc:
            return _note(None, f"faster-whisper model unavailable ({exc})")

    def try_api():
        if settings.transcription_api_base and settings.transcription_api_key:
            return (
                OpenAICompatibleProvider(
                    settings.transcription_api_base,
                    settings.transcription_api_key,
                    settings.transcription_model,
                ),
                "",
            )
        return _note(None, "no C2C_TRANSCRIPTION_API_BASE / C2C_TRANSCRIPTION_API_KEY set")

    by_name = {"vosk": try_vosk, "faster-whisper": try_faster_whisper,
               "openai-compatible": try_api, "none": lambda: (None, "transcription disabled")}

    if preferred in by_name:
        provider, note = by_name[preferred]()
        if provider is None and preferred != "none":
            raise ProviderUnavailableError(
                message=f"Transcription provider '{preferred}' is not available on this server.",
                log=note or "",
            )
        return provider, note

    # auto: local first (private), then API, then skip
    for resolver in (try_vosk, try_faster_whisper, try_api):
        provider, note = resolver()
        if provider is not None:
            return provider, ""
    return None, "No local ASR model found and no API provider configured. " \
                 "Clips will be scored from audio & visual signals only; captions " \
                 "are unavailable. Run scripts/fetch-models.sh or set C2C_TRANSCRIPTION_API_*."


def _note(provider: None, note: str):
    return provider, note
