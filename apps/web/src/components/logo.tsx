export function LogoMark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden>
      <rect x="1" y="1" width="30" height="30" rx="8" fill="#18181C" stroke="#3A3A43" />
      <path d="M12.5 10.5L22 16l-9.5 5.5v-11Z" fill="#6D5BFF" />
      <path d="M8 7v18M24 7v18" stroke="#55555F" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ size = 26, withText = true }: { size?: number; withText?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark size={size} />
      {withText && (
        <span className="text-[15px] font-semibold tracking-tight text-ink-100">
          Click to <span className="text-accent">Clip</span>
        </span>
      )}
    </span>
  );
}
