import Link from "next/link";
import { HeroForm } from "@/components/landing/hero-form";
import { Logo } from "@/components/logo";

const STEPS = [
  {
    n: "01",
    title: "Paste or upload your video",
    body: "Drop in a link or upload a file. We only ever process content you're authorized to use.",
  },
  {
    n: "02",
    title: "AI analyzes the content",
    body: "Transcript, audio energy, scene changes and layout — everything is scored together.",
  },
  {
    n: "03",
    title: "Review the best clips",
    body: "Get the top 10 highlights with scores, timestamps and a reason for each pick.",
  },
  {
    n: "04",
    title: "Customize and download",
    body: "Trim, reframe, caption (EN · हिंदी · Hinglish) and export vertical Shorts in one click.",
  },
];

const FEATURES = [
  {
    title: "AI clip detection",
    body: "Deterministic multi-signal scoring — audio energy, scene changes, transcript salience, hook strength — with optional LLM refinement.",
    icon: "M13 2 3 14h7l-1 8 10-12h-7l1-8Z",
  },
  {
    title: "Automatic captions",
    body: "Word-timed captions from the transcript, exported as SRT, VTT or JSON — always editable until you export.",
    icon: "M4 6h16M4 12h10M4 18h7",
  },
  {
    title: "Hinglish captions",
    body: "Natural creator-style Hinglish and Hindi modes — offline rule-based tier, or plug in any LLM provider for best quality.",
    icon: "M12 3v18M5 8l7-5 7 5M7 21l5-8 5 8",
  },
  {
    title: "Facecam detection",
    body: "We detect small, stable facecams with a confidence score. Confirm it, or drag your own region — you're always in control.",
    icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 9a8 8 0 0 1 16 0",
  },
  {
    title: "Vertical Shorts",
    body: "1080×1920 with center crop, smart subject tracking or facecam + gameplay split layouts.",
    icon: "M9 2h6a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1Z",
  },
  {
    title: "Download-ready",
    body: "MP4 in 720p / 1080p / original, plus caption files and a portable project JSON. No watermarks, no accounts.",
    icon: "M12 3v12m0 0 4-4m-4 4-4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2",
  },
];

export default function LandingPage() {
  return (
    <div className="relative min-h-screen overflow-x-clip">
      {/* ambient background */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-[520px]"
        style={{
          background:
            "radial-gradient(600px 280px at 50% -40px, rgba(109,91,255,0.22), transparent 70%)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
          maskImage: "radial-gradient(ellipse 80% 50% at 50% 0%, black 30%, transparent 75%)",
        }}
      />

      {/* header */}
      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Link href="/" aria-label="Click to Clip home">
          <Logo />
        </Link>
        <nav className="hidden items-center gap-7 text-sm text-ink-300 md:flex">
          <a href="#workflow" className="transition-colors hover:text-ink-100">
            How it works
          </a>
          <a href="#features" className="transition-colors hover:text-ink-100">
            Features
          </a>
          <a
            href="https://github.com/macvolz/click-to-clip"
            className="transition-colors hover:text-ink-100"
            target="_blank"
            rel="noreferrer"
          >
            GitHub
          </a>
        </nav>
        <Link href="/studio">
          <span className="inline-flex h-9 items-center rounded-lg bg-ink-700 px-4 text-sm font-medium text-ink-100 ring-1 ring-inset ring-white/10 transition-colors hover:bg-ink-600">
            Open Studio
          </span>
        </Link>
      </header>

      {/* hero */}
      <section className="relative z-10 mx-auto max-w-6xl px-6 pb-24 pt-16 sm:pt-24">
        <div className="mx-auto flex max-w-3xl flex-col items-center text-center">
          <span className="animate-fade-up inline-flex items-center gap-2 rounded-full border border-ink-600/80 bg-ink-800/60 px-3.5 py-1.5 text-[12px] font-medium text-ink-200">
            <span className="h-1.5 w-1.5 rounded-full bg-accent" />
            Open source · Self-hostable · Your files stay yours
          </span>
          <h1
            className="animate-fade-up mt-6 text-balance text-5xl font-bold leading-[1.05] tracking-tight text-white sm:text-6xl"
            style={{ animationDelay: "60ms" }}
          >
            Turn long videos into
            <span className="bg-gradient-to-r from-[#8F7BFF] to-[#5B8CFF] bg-clip-text text-transparent">
              {" "}
              clips worth watching
            </span>
            .
          </h1>
          <p
            className="animate-fade-up mt-5 max-w-xl text-pretty text-lg leading-relaxed text-ink-300"
            style={{ animationDelay: "120ms" }}
          >
            Paste your video, let AI find the best moments, and turn them into
            ready-to-post clips — captions, vertical layouts and downloads included.
          </p>
          <div className="animate-fade-up mt-9 w-full" style={{ animationDelay: "180ms" }}>
            <HeroForm />
          </div>
        </div>
      </section>

      {/* workflow */}
      <section id="workflow" className="relative z-10 mx-auto max-w-6xl px-6 pb-24">
        <div className="mx-auto max-w-xl text-center">
          <h2 className="text-3xl font-bold tracking-tight text-white">
            From upload to upload-ready in four steps
          </h2>
          <p className="mt-3 text-ink-300">
            A real pipeline behind every stage — no fake progress bars.
          </p>
        </div>
        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => (
            <div
              key={s.n}
              className="group relative rounded-xl border border-ink-700/80 bg-ink-850/60 p-6 transition-colors hover:border-ink-500/60"
              style={{ animationDelay: `${i * 60}ms` }}
            >
              <div className="flex items-center gap-3">
                <span className="font-mono text-[13px] font-medium text-accent">{s.n}</span>
                <span className="h-px flex-1 bg-ink-700" />
              </div>
              <h3 className="mt-4 text-[15px] font-semibold text-ink-100">{s.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-300">{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* features */}
      <section id="features" className="relative z-10 mx-auto max-w-6xl px-6 pb-28">
        <div className="mx-auto max-w-xl text-center">
          <h2 className="text-3xl font-bold tracking-tight text-white">
            Built for creators, not just for demos
          </h2>
          <p className="mt-3 text-ink-300">
            Every feature runs on a modular, open-source AI architecture you can extend.
          </p>
        </div>
        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <div
              key={f.title}
              className="rounded-xl border border-ink-700/80 bg-ink-850/60 p-6 transition-all hover:border-ink-500/60 hover:bg-ink-850"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent-soft text-accent ring-1 ring-inset ring-accent/25">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none">
                  <path d={f.icon} stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </div>
              <h3 className="mt-4 text-[15px] font-semibold text-ink-100">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-300">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="relative z-10 mx-auto max-w-6xl px-6 pb-28">
        <div className="relative overflow-hidden rounded-2xl border border-ink-700/80 bg-ink-850/80 px-8 py-14 text-center">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0"
            style={{
              background:
                "radial-gradient(500px 200px at 50% 0%, rgba(109,91,255,0.18), transparent 70%)",
            }}
          />
          <h2 className="relative text-3xl font-bold tracking-tight text-white">
            Ready to clip?
          </h2>
          <p className="relative mx-auto mt-3 max-w-md text-ink-300">
            Open the studio, drop in a video, and watch the highlights appear.
          </p>
          <div className="relative mt-7">
            <Link
              href="/studio"
              className="inline-flex h-12 items-center justify-center rounded-lg bg-accent px-7 text-[15px] font-medium text-white shadow-glow transition-all hover:bg-accent-hover"
            >
              Open the Studio
            </Link>
          </div>
        </div>
      </section>

      {/* footer */}
      <footer className="relative z-10 border-t border-ink-800">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 py-8 text-[13px] text-ink-400 sm:flex-row">
          <Logo size={20} />
          <nav className="flex flex-wrap items-center justify-center gap-5">
            <a href="https://github.com/macvolz/click-to-clip" target="_blank" rel="noreferrer" className="hover:text-ink-200">
              GitHub
            </a>
            <a href="https://github.com/macvolz/click-to-clip#readme" target="_blank" rel="noreferrer" className="hover:text-ink-200">
              Documentation
            </a>
            <a href="https://github.com/macvolz/click-to-clip#privacy" target="_blank" rel="noreferrer" className="hover:text-ink-200">
              Privacy
            </a>
            <a href="https://github.com/macvolz/click-to-clip/blob/main/LICENSE" target="_blank" rel="noreferrer" className="hover:text-ink-200">
              MIT License
            </a>
          </nav>
          <p>Only processes content you own or are authorized to use.</p>
        </div>
      </footer>
    </div>
  );
}
