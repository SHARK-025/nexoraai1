/** Exact vector lockup recreated from the uploaded NEXORA AI brand sheet (dark-mode optimized).
 * Contains only the F continuous-path icon, NEXORA wordmark, AI pill, and tagline —
 * zero "PRIMARY LOCKUP" label and zero bottom explanatory caption.
 */
export function NexoraLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      {/* Continuous-path F icon mark (Midnight #10172A, Violet #635BFF, Cyan #27C7D9) */}
      <svg
        width={compact ? 30 : 34}
        height={compact ? 36 : 40}
        viewBox="0 0 64 76"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0"
        aria-hidden="true"
      >
        {/* Vertical stem: bottom node up to top bend */}
        <path
          d="M16 64V18C16 14.686 18.686 12 22 12"
          stroke="#635BFF"
          strokeWidth="9"
          strokeLinecap="round"
        />
        {/* Middle horizontal decision branch */}
        <path
          d="M16 38H44"
          stroke="#635BFF"
          strokeWidth="8.5"
          strokeLinecap="round"
        />
        {/* Top horizontal execution bar */}
        <path
          d="M21 12H48"
          stroke="#27C7D9"
          strokeWidth="8.5"
          strokeLinecap="round"
        />
        {/* Top-right cyan diamond arrow head */}
        <path d="M47 3.5L58.5 12L47 20.5L40 12L47 3.5Z" fill="#27C7D9" />
        {/* Bottom human-intention cyan node */}
        <circle cx="16" cy="64" r="6.8" fill="#27C7D9" />
        {/* Middle AI core node (cyan ring + violet center) */}
        <circle cx="16" cy="38" r="7.5" fill="#27C7D9" />
        <circle cx="16" cy="38" r="3.6" fill="#635BFF" />
        {/* Right decision branch endpoint (white ring + violet dot) */}
        <circle cx="44" cy="38" r="6" fill="#FFFFFF" />
        <circle cx="44" cy="38" r="2.6" fill="#635BFF" />
      </svg>

      {/* Wordmark + AI pill + tagline */}
      <div className="min-w-0 leading-none">
        <div className="flex items-center gap-1.5">
          <span className="text-[17px] font-bold tracking-[0.04em] text-sidebar-foreground">
            NEXORA
          </span>
          <span className="inline-flex items-center justify-center rounded-md bg-[#635BFF] px-1.5 py-[3px] text-[11px] font-bold tracking-wide text-white shadow-sm">
            AI
          </span>
        </div>
        <p className="mt-1.5 text-[7.5px] font-medium uppercase tracking-[0.18em] text-sidebar-muted whitespace-nowrap">
          From Intent to Execution.
        </p>
      </div>
    </div>
  );
}
