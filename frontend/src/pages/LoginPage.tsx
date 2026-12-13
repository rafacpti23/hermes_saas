import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { BrandPanel } from "../components/BrandPanel";
import { Field } from "../components/Field";
import { Spinner } from "../components/Spinner";
import {
  AuthError,
  DEMO_EMAIL,
  DEMO_MODE,
  DEMO_PASSWORD,
  messageFor,
  signIn,
} from "../lib/auth";
import type { Session } from "../lib/auth";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

interface FieldErrors {
  email?: string;
  password?: string;
}

type Status = "idle" | "loading" | "success";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [shakeKey, setShakeKey] = useState(0);
  const [status, setStatus] = useState<Status>("idle");
  const [session, setSession] = useState<Session | null>(null);

  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const [focusRequest, setFocusRequest] = useState<"email" | "password" | null>(
    null,
  );

  const loading = status === "loading";

  // Foco depois do render: o input fica desabilitado durante o loading,
  // então focar no mesmo tick do catch não pegaria o campo.
  useEffect(() => {
    if (!focusRequest || loading) return;

    const target = focusRequest === "email" ? emailRef.current : passwordRef.current;
    if (target) {
      target.focus();
      if (focusRequest === "password") target.select();
    }
    setFocusRequest(null);
  }, [focusRequest, loading]);

  function resetMessages() {
    setFormError(null);
    setErrors((current) => (current.email || current.password ? {} : current));
  }

  function validate(): FieldErrors {
    const next: FieldErrors = {};

    if (!email.trim()) {
      next.email = "Informe seu e-mail.";
    } else if (!EMAIL_PATTERN.test(email.trim())) {
      next.email = "Digite um e-mail válido, como nome@empresa.com.";
    }

    if (!password) {
      next.password = "Informe sua senha.";
    } else if (password.length < 6) {
      next.password = "A senha tem no mínimo 6 caracteres.";
    }

    return next;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading) return;

    const next = validate();
    setErrors(next);

    if (next.email) {
      setFocusRequest("email");
      return;
    }
    if (next.password) {
      setFocusRequest("password");
      return;
    }

    setFormError(null);
    setStatus("loading");

    try {
      const activeSession = await signIn(email, password);
      setSession(activeSession);
      setStatus("success");
    } catch (error) {
      const code = error instanceof AuthError ? error.code : "unknown";
      setStatus("idle");
      setFormError(messageFor(code));
      if (code === "invalid_credentials") {
        setErrors({ password: "Confira a senha e tente novamente." });
        setShakeKey((key) => key + 1);
        setFocusRequest("password");
      }
      if (code === "network" || code === "timeout" || code === "server") {
        setShakeKey((key) => key + 1);
      }
    }
  }

  function fillDemoCredentials() {
    setEmail(DEMO_EMAIL);
    setPassword(DEMO_PASSWORD);
    setErrors({});
    setFormError(null);
    setFocusRequest("password");
  }

  function signOut() {
    setSession(null);
    setStatus("idle");
    setPassword("");
    setErrors({});
    setFormError(null);
    setFocusRequest("email");
  }

  return (
    <div className="relative min-h-dvh overflow-hidden bg-ink-900">
      {/* Fundo: brilhos suaves + grade discreta */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <div className="absolute -left-40 -top-40 h-[520px] w-[520px] rounded-full bg-papi-600/20 blur-[130px]" />
        <div className="absolute -bottom-52 right-[-10%] h-[540px] w-[540px] rounded-full bg-papi-500/10 blur-[150px]" />
        <div className="absolute left-1/2 top-1/3 h-[300px] w-[300px] -translate-x-1/2 rounded-full bg-emerald-400/[0.06] blur-[110px] motion-safe:animate-drift" />
        <div
          className="absolute inset-0 opacity-[0.16]"
          style={{
            backgroundImage:
              "linear-gradient(to right, rgba(255,255,255,.06) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,.06) 1px, transparent 1px)",
            backgroundSize: "56px 56px",
            maskImage:
              "radial-gradient(ellipse at 50% 0%, black 10%, transparent 72%)",
            WebkitMaskImage:
              "radial-gradient(ellipse at 50% 0%, black 10%, transparent 72%)",
          }}
        />
      </div>

      <main className="relative mx-auto grid min-h-dvh w-full max-w-6xl grid-cols-1 items-center gap-10 px-5 py-10 sm:px-8 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16 lg:py-14">
        <BrandPanel />

        <section
          aria-labelledby="login-heading"
          className="w-full max-w-[460px] justify-self-center lg:justify-self-end"
        >
          <div
            aria-busy={loading}
            className="relative overflow-hidden rounded-3xl border border-white/10 bg-ink-700/70 p-6 shadow-card backdrop-blur-xl sm:p-8"
          >
            {/* Barra de progresso do carregamento */}
            <div
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-[2px] overflow-hidden"
            >
              {loading ? (
                <div className="h-full w-1/3 bg-gradient-to-r from-transparent via-papi-400 to-transparent motion-safe:animate-shimmer" />
              ) : null}
            </div>

            {status === "success" && session ? (
              <div className="animate-fade-up flex flex-col items-center gap-3 py-8 text-center">
                <span className="flex h-14 w-14 items-center justify-center rounded-2xl border border-papi-500/30 bg-papi-500/15 text-papi-300">
                  <svg viewBox="0 0 24 24" fill="none" className="h-7 w-7">
                    <path
                      d="m5 13 4.5 4.5L19 7"
                      stroke="currentColor"
                      strokeWidth="2.2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </span>
                <h2 className="text-xl font-bold text-white">Login realizado</h2>
                <p className="max-w-[300px] text-[13.5px] leading-relaxed text-white/55">
                  Bem-vindo, {session.name}. O painel do orquestrador entra na
                  próxima versão — esta é a validação do fluxo de entrada.
                </p>
                <button
                  type="button"
                  onClick={signOut}
                  className="mt-2 rounded-xl border border-white/10 px-4 py-2 text-[13px] font-medium text-white/70 transition-colors hover:border-white/25 hover:text-white"
                >
                  Sair
                </button>
              </div>
            ) : (
              <>
                <header className="space-y-1.5">
                  <h2
                    id="login-heading"
                    className="text-[22px] font-bold tracking-tight text-white"
                  >
                    Entrar na sua conta
                  </h2>
                  <p className="text-[13.5px] leading-relaxed text-white/45">
                    Use as credenciais do seu time para abrir o painel do
                    orquestrador.
                  </p>
                </header>

                {/* Área reservada: o alerta entra sem empurrar o formulário */}
                <div className="mt-4 min-h-[58px]">
                  {formError ? (
                    <div
                      key={shakeKey}
                      role="alert"
                      aria-live="assertive"
                      className="motion-safe:animate-shake flex items-start gap-2.5 rounded-xl border border-red-500/25 bg-red-500/10 px-3.5 py-2.5"
                    >
                      <svg
                        viewBox="0 0 24 24"
                        fill="none"
                        aria-hidden="true"
                        className="mt-[1px] h-4 w-4 shrink-0 text-red-400"
                      >
                        <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.7" />
                        <path
                          d="M12 7.5v5.5"
                          stroke="currentColor"
                          strokeWidth="1.9"
                          strokeLinecap="round"
                        />
                        <circle cx="12" cy="16.4" r="1.1" fill="currentColor" />
                      </svg>
                      <p className="text-[13px] font-medium leading-snug text-red-200">
                        {formError}
                      </p>
                    </div>
                  ) : null}
                </div>

                <form onSubmit={handleSubmit} noValidate className="mt-1 space-y-2">
                  <Field
                    id="email"
                    ref={emailRef}
                    label="E-mail"
                    type="email"
                    name="email"
                    value={email}
                    onChange={(event) => {
                      setEmail(event.target.value);
                      resetMessages();
                    }}
                    placeholder="voce@empresa.com"
                    autoComplete="username"
                    autoCapitalize="none"
                    autoCorrect="off"
                    spellCheck={false}
                    inputMode="email"
                    disabled={loading}
                    error={errors.email}
                    icon={
                      <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
                        <rect
                          x="3"
                          y="5"
                          width="18"
                          height="14"
                          rx="3"
                          stroke="currentColor"
                          strokeWidth="1.6"
                        />
                        <path
                          d="m4.5 8 6.6 4.6a1.5 1.5 0 0 0 1.8 0L19.5 8"
                          stroke="currentColor"
                          strokeWidth="1.6"
                          strokeLinecap="round"
                        />
                      </svg>
                    }
                  />

                  <Field
                    id="password"
                    ref={passwordRef}
                    label="Senha"
                    type={showPassword ? "text" : "password"}
                    name="password"
                    value={password}
                    onChange={(event) => {
                      setPassword(event.target.value);
                      resetMessages();
                    }}
                    placeholder="••••••••"
                    autoComplete="current-password"
                    disabled={loading}
                    error={errors.password}
                    icon={
                      <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
                        <rect
                          x="4"
                          y="10"
                          width="16"
                          height="10"
                          rx="2.5"
                          stroke="currentColor"
                          strokeWidth="1.6"
                        />
                        <path
                          d="M8 10V7.5a4 4 0 1 1 8 0V10"
                          stroke="currentColor"
                          strokeWidth="1.6"
                          strokeLinecap="round"
                        />
                      </svg>
                    }
                    trailing={
                      <button
                        type="button"
                        onClick={() => setShowPassword((value) => !value)}
                        aria-label={showPassword ? "Ocultar senha" : "Mostrar senha"}
                        aria-pressed={showPassword}
                        disabled={loading}
                        className="flex h-9 w-9 items-center justify-center rounded-lg text-white/40 transition-colors hover:bg-white/5 hover:text-white/80 disabled:opacity-40"
                      >
                        {showPassword ? (
                          <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
                            <path
                              d="M3 3l18 18M10.6 10.7a2 2 0 0 0 2.8 2.8M9.9 5.4A9.7 9.7 0 0 1 12 5.2c5 0 8.6 4.4 9.6 6.1.2.4.2.9 0 1.3a17 17 0 0 1-3 3.9M6.3 7.3A17 17 0 0 0 2.4 12.5c-.2.4-.2.9 0 1.3 1 1.7 4.6 6.1 9.6 6.1 1.2 0 2.4-.3 3.4-.7"
                              stroke="currentColor"
                              strokeWidth="1.6"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </svg>
                        ) : (
                          <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]">
                            <path
                              d="M2.4 12.5a1.4 1.4 0 0 1 0-1.3C3.4 9.5 7 5.1 12 5.1s8.6 4.4 9.6 6.1c.2.4.2.9 0 1.3-1 1.7-4.6 6.1-9.6 6.1s-8.6-4.4-9.6-6.1Z"
                              stroke="currentColor"
                              strokeWidth="1.6"
                              strokeLinejoin="round"
                            />
                            <circle cx="12" cy="12" r="2.6" stroke="currentColor" strokeWidth="1.6" />
                          </svg>
                        )}
                      </button>
                    }
                  />

                  <div className="flex items-center justify-between pb-1 pt-0.5">
                    <label className="inline-flex cursor-pointer select-none items-center gap-2 text-[12.5px] text-white/55">
                      <input
                        type="checkbox"
                        checked={remember}
                        onChange={(event) => setRemember(event.target.checked)}
                        disabled={loading}
                        className="h-4 w-4 cursor-pointer rounded border-white/20 bg-ink-800 accent-papi-500 focus-visible:ring-papi-400"
                      />
                      Manter conectado
                    </label>

                    {DEMO_MODE ? (
                      <span className="rounded-md border border-amber-400/25 bg-amber-400/10 px-2 py-0.5 text-[11px] font-medium text-amber-200/80">
                        modo demonstração
                      </span>
                    ) : null}
                  </div>

                  <button
                    type="submit"
                    disabled={loading}
                    className="group mt-1 flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-papi-500 text-[15px] font-semibold text-ink-900 shadow-[0_10px_30px_-12px_rgba(0,196,106,.8)] transition-all duration-200 hover:bg-papi-400 active:scale-[0.994] disabled:cursor-progress disabled:bg-papi-500/70 disabled:shadow-none"
                  >
                    {loading ? (
                      <>
                        <Spinner />
                        Entrando…
                      </>
                    ) : (
                      <>
                        Entrar
                        <svg
                          viewBox="0 0 24 24"
                          fill="none"
                          aria-hidden="true"
                          className="h-[18px] w-[18px] transition-transform duration-200 group-hover:translate-x-0.5"
                        >
                          <path
                            d="M5 12h14m0 0-6-6m6 6-6 6"
                            stroke="currentColor"
                            strokeWidth="2"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          />
                        </svg>
                      </>
                    )}
                  </button>

                  <span aria-live="polite" className="sr-only">
                    {loading ? "Verificando credenciais, aguarde." : ""}
                  </span>
                </form>

                {DEMO_MODE ? (
                  <div className="mt-4 flex flex-col gap-1.5 rounded-xl border border-papi-500/20 bg-papi-500/[0.06] px-3.5 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <p className="text-[12px] leading-snug text-papi-100/70">
                      Senha errada mostra o erro;{" "}
                      <span className="font-medium text-papi-200">
                        {DEMO_EMAIL}
                      </span>{" "}
                      /{" "}
                      <span className="font-mono text-[11.5px] text-papi-200">
                        {DEMO_PASSWORD}
                      </span>{" "}
                      entra.
                    </p>
                    <button
                      type="button"
                      onClick={fillDemoCredentials}
                      disabled={loading}
                      className="shrink-0 text-left text-[12px] font-semibold text-papi-300 underline underline-offset-2 transition-colors hover:text-papi-200 disabled:opacity-50"
                    >
                      Preencher
                    </button>
                  </div>
                ) : null}
              </>
            )}
          </div>

          <p className="mt-4 text-center text-[11.5px] leading-relaxed text-white/25">
            Acesso monitorado. Ao entrar você concorda com os termos de uso da
            Papi API.
          </p>
        </section>
      </main>
    </div>
  );
}
