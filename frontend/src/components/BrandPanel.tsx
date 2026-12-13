import type { ReactNode } from "react";
import { Logo } from "./Logo";

interface Highlight {
  title: string;
  description: string;
  icon: ReactNode;
}

const HIGHLIGHTS: Highlight[] = [
  {
    title: "Instâncias sob demanda",
    description: "Suba, reinicie e escale containers Hermes sem sair do painel.",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
        <path
          d="M21 8.5 12 13 3 8.5M12 13v8.5M21 8.5v7L12 21l-9-5.5v-7L12 3l9 5.5Z"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    ),
  },
  {
    title: "Canais conectados",
    description: "WhatsApp, Telegram e webhooks com status em tempo real.",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
        <path
          d="M8 12h8M4.5 7.5A6 6 0 0 1 10 4h4M19.5 16.5A6 6 0 0 1 14 20h-4M17 8l3-3-3-3M7 16l-3 3 3 3"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    ),
  },
  {
    title: "Observabilidade",
    description: "Logs e eventos no Supabase para achar a falha antes do cliente.",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
        <path
          d="M4 19V9m5 10V5m5 14v-6m5 6V8"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    ),
  },
];

export function BrandPanel() {
  return (
    <section className="flex flex-col gap-8 lg:gap-12">
      <Logo />

      <div className="max-w-xl space-y-4">
        <p className="inline-flex items-center gap-2 rounded-full border border-papi-500/25 bg-papi-500/[0.08] px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-papi-200">
          <span className="h-1.5 w-1.5 rounded-full bg-papi-400" />
          Orquestrador de agentes
        </p>
        <h1 className="text-balance text-[34px] font-extrabold leading-[1.08] tracking-tight text-white sm:text-[44px]">
          Seus agentes Hermes,
          <br />
          <span className="bg-gradient-to-r from-papi-200 via-papi-300 to-papi-500 bg-clip-text text-transparent">
            sob controle.
          </span>
        </h1>
        <p className="max-w-md text-[15px] leading-relaxed text-white/55">
          Instâncias, canais e logs no mesmo lugar — do primeiro deploy ao último
          webhook processado.
        </p>
      </div>

      <ul className="hidden max-w-lg gap-3 md:grid">
        {HIGHLIGHTS.map((item) => (
          <li
            key={item.title}
            className="flex items-start gap-3.5 rounded-2xl border border-white/[0.06] bg-white/[0.02] p-3.5 transition-colors duration-300 hover:border-papi-500/25 hover:bg-papi-500/[0.04]"
          >
            <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-papi-500/20 bg-papi-500/10 text-papi-300">
              {item.icon}
            </span>
            <span>
              <span className="block text-[13.5px] font-semibold text-white/90">
                {item.title}
              </span>
              <span className="mt-0.5 block text-[12.5px] leading-snug text-white/45">
                {item.description}
              </span>
            </span>
          </li>
        ))}
      </ul>

      <p className="hidden items-center gap-2 text-[12px] text-white/25 sm:flex">
        <span>Papi API</span>
        <span className="h-1 w-1 rounded-full bg-white/20" />
        <span>Hermes Orchestrator</span>
        <span className="h-1 w-1 rounded-full bg-white/20" />
        <span>ambiente de teste</span>
      </p>
    </section>
  );
}
