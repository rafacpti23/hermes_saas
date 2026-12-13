/**
 * Cliente de autenticação da tela de entrada.
 *
 * Com VITE_API_URL definido, fala com o orquestrador (POST /auth/login).
 * Sem VITE_API_URL, roda em modo demonstração: credenciais de teste e
 * latência simulada, para a equipe validar estados de erro e carregamento
 * antes do backend de usuários existir.
 */

const API_BASE_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

export const DEMO_MODE = API_BASE_URL === "";
export const DEMO_EMAIL = "demo@papi.api.br";
export const DEMO_PASSWORD = "hermes123";

export type AuthErrorCode =
  | "invalid_credentials"
  | "rate_limited"
  | "network"
  | "timeout"
  | "server"
  | "unknown";

export class AuthError extends Error {
  readonly code: AuthErrorCode;

  constructor(code: AuthErrorCode, message?: string) {
    super(message ?? code);
    this.name = "AuthError";
    this.code = code;
  }
}

export interface Session {
  email: string;
  name: string;
  token: string;
}

const REQUEST_TIMEOUT_MS = 15_000;

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function signIn(email: string, password: string): Promise<Session> {
  const normalizedEmail = email.trim().toLowerCase();

  if (DEMO_MODE) {
    await sleep(900);
    if (normalizedEmail !== DEMO_EMAIL || password !== DEMO_PASSWORD) {
      throw new AuthError("invalid_credentials");
    }
    return { email: normalizedEmail, name: "Rafa Martins", token: "demo-session" };
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ email: normalizedEmail, password }),
      signal: controller.signal,
    });
  } catch (error) {
    throw new AuthError(
      error instanceof DOMException && error.name === "AbortError" ? "timeout" : "network",
    );
  } finally {
    clearTimeout(timeout);
  }

  if (response.status === 401 || response.status === 403) {
    throw new AuthError("invalid_credentials");
  }
  if (response.status === 429) {
    throw new AuthError("rate_limited");
  }
  if (!response.ok) {
    throw new AuthError("server");
  }

  const data = (await response.json().catch(() => null)) as
    | { token?: string; user?: { name?: string; email?: string } }
    | null;

  if (!data?.token) {
    throw new AuthError("unknown");
  }

  return {
    token: data.token,
    email: data.user?.email ?? normalizedEmail,
    name: data.user?.name ?? normalizedEmail.split("@")[0],
  };
}

export function messageFor(code: AuthErrorCode): string {
  switch (code) {
    case "invalid_credentials":
      return "E-mail ou senha incorretos. Confira os dados e tente de novo.";
    case "rate_limited":
      return "Muitas tentativas seguidas. Aguarde um minuto antes de tentar novamente.";
    case "timeout":
      return "O servidor demorou para responder. Verifique sua conexão e tente de novo.";
    case "network":
      return "Não conseguimos falar com o servidor. Verifique sua conexão.";
    case "server":
      return "O servidor encontrou um problema. Tente novamente em instantes.";
    default:
      return "Não foi possível entrar agora. Tente novamente em instantes.";
  }
}
