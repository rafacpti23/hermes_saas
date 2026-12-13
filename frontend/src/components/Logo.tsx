interface LogoProps {
  className?: string;
}

export function LogoMark({ className = "h-9 w-9" }: LogoProps) {
  return (
    <svg viewBox="0 0 40 40" className={className} role="img" aria-label="Papi">
      <defs>
        <linearGradient id="papi-bubble" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#4FE7A6" />
          <stop offset="55%" stopColor="#00C46A" />
          <stop offset="100%" stopColor="#00A257" />
        </linearGradient>
      </defs>
      <path
        d="M9 2h22a7 7 0 0 1 7 7v16a7 7 0 0 1-7 7H18.4l-7.9 6.1a1.4 1.4 0 0 1-2.25-1.11V32A7 7 0 0 1 2 25V9a7 7 0 0 1 7-7Z"
        fill="url(#papi-bubble)"
      />
      <path
        d="M13.6 29.5V13.2h4.3v1.6a6.4 6.4 0 0 1 4.9-2c4.2 0 7.2 3.3 7.2 8s-3.1 8.2-7.5 8.2a6 6 0 0 1-4.4-1.7v2.2Zm7.9-5.1c2.2 0 3.7-1.6 3.7-4.1s-1.5-4-3.7-4-3.8 1.6-3.8 4 1.6 4.1 3.8 4.1Z"
        fill="#04140D"
      />
    </svg>
  );
}

export function Logo({ className = "" }: LogoProps) {
  return (
    <div className={`flex items-center gap-2.5 ${className}`}>
      <LogoMark />
      <span className="text-[22px] font-bold tracking-tight text-white">
        p<span className="text-papi-400">A</span>pi
        <span className="ml-1.5 rounded-md border border-white/15 px-1.5 py-0.5 align-middle text-[10px] font-semibold uppercase tracking-[0.14em] text-white/55">
          Hermes
        </span>
      </span>
    </div>
  );
}
