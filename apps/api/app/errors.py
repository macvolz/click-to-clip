"""Typed, user-facing errors.

Every error carries:
- ``code``      stable machine-readable identifier
- ``message``   human-readable explanation (shown in the UI)
- ``hint``      what the user can do about it
- ``retryable`` whether retrying makes sense
- ``log``       technical detail (never shown to end users in the UI)
"""
from __future__ import annotations


class C2CError(Exception):
    code = "internal_error"
    message = "Something went wrong."
    hint = "Please try again. If the problem persists, check the server logs."
    retryable = False

    def __init__(self, message: str | None = None, hint: str | None = None,
                 log: str | None = None, retryable: bool | None = None):
        self.message = message or self.__class__.message
        self.hint = hint or self.__class__.hint
        self.log = log or ""
        self.retryable = self.__class__.retryable if retryable is None else retryable
        super().__init__(self.message)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
            "retryable": self.retryable,
            "log": self.log,
        }


class InvalidURLError(C2CError):
    code = "invalid_url"
    message = "That doesn't look like a supported video URL."
    hint = "Paste a full link, e.g. https://www.youtube.com/watch?v=… or upload a video file instead."
    retryable = True


class UnsupportedSourceError(C2CError):
    code = "unsupported_source"
    message = "We can't process videos from that source."
    hint = "Currently supported: direct file upload, and YouTube links (you provide the source file — see the note on the source card)."
    retryable = True


class PrivateVideoError(C2CError):
    code = "private_video"
    message = "That video appears to be private, unlisted, or removed, so we couldn't read its metadata."
    hint = "Double-check the link, or upload the video file directly."
    retryable = True


class UnauthorizedSourceError(C2CError):
    code = "unauthorized_source"
    message = "Click to Clip only processes content you own or are authorized to use. We don't download videos from streaming platforms on your behalf."
    hint = "If you own this video (or have permission), upload the original file or an authorized export and we'll process it locally."
    retryable = False


class VideoTooLongError(C2CError):
    code = "video_too_long"
    message = "That video is longer than the maximum supported length."
    hint = "Split the recording into parts, or raise C2C_MAX_DURATION_HOURS on the server."
    retryable = False


class FileTooLargeError(C2CError):
    code = "file_too_large"
    message = "That file is larger than the upload limit."
    hint = "Re-encode the video at a lower bitrate, or raise C2C_MAX_UPLOAD_MB on the server."
    retryable = False


class InvalidMediaError(C2CError):
    code = "invalid_media"
    message = "We couldn't find a playable video stream in that file."
    hint = "Make sure the file is a complete video (MP4, MOV, WebM, MKV, …) and not corrupted."
    retryable = True


class TranscriptionFailedError(C2CError):
    code = "transcription_failed"
    message = "Video processing failed while generating the transcript."
    hint = "Please try uploading a different file, or check the audio track. You can also configure a different transcription provider (C2C_TRANSCRIPTION_PROVIDER)."
    retryable = True


class ProviderUnavailableError(C2CError):
    code = "provider_unavailable"
    message = "The requested AI provider is not available on this server."
    hint = "Check the server logs and environment configuration (.env.example documents every key)."
    retryable = True


class FfmpegMissingError(C2CError):
    code = "ffmpeg_missing"
    message = "The server is missing the FFmpeg binary needed for video processing."
    hint = "Install ffmpeg, or set C2C_FFMPEG_PATH. In containers, the image already includes it."
    retryable = False


class DiskSpaceError(C2CError):
    code = "disk_space_insufficient"
    message = "There isn't enough free disk space to process this video."
    hint = "Free up space on the server and try again."
    retryable = True


class NotFoundError(C2CError):
    code = "not_found"
    message = "We couldn't find that resource."
    hint = "It may have been deleted, or the link is wrong."
    retryable = False


class RateLimitedError(C2CError):
    code = "rate_limited"
    message = "Too many requests — please slow down."
    hint = "Wait a minute and try again."
    retryable = True


class ExportFailedError(C2CError):
    code = "export_failed"
    message = "Video export failed."
    hint = "Try a lower quality setting, or check the server logs for details."
    retryable = True
