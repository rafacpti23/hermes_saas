/**
 * Papi Hermes Orchestrator — HTTP Client.
 *
 * Usa fetch nativo (compativel com Nitro/edge/Node).
 * Todas as chamadas sao server-only — nunca importe no browser.
 *
 * Uso:
 *   import { hermesClient } from "~/lib/hermes/client";
 *   const instances = await hermesClient.listInstances();
 */
import {
  InstanceResponseSchema,
  ListInstancesResponseSchema,
  UsageResponseSchema,
  HealthResponseSchema,
  type CreateInstanceRequest,
  type UpdateInstanceRequest,
  type InstanceResponse,
  type ListInstancesResponse,
  type UsageResponse,
  type HealthResponse,
} from "./schemas";

// ---------------------------------------------------------------------------
// Config — lida via env vars do server (TanStack Start / Nitro)
// ---------------------------------------------------------------------------
function getConfig() {
  const baseUrl = process.env.HERMES_ORCHESTRATOR_URL;
  const masterKey = process.env.HERMES_MASTER_KEY;

  if (!baseUrl) throw new Error("HERMES_ORCHESTRATOR_URL not set");
  if (!masterKey) throw new Error("HERMES_MASTER_KEY not set");

  return { baseUrl: baseUrl.replace(/\/+$/, ""), masterKey };
}

// ---------------------------------------------------------------------------
// Base fetch helper
// ---------------------------------------------------------------------------
class HermesApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
  ) {
    super(`Hermes API ${status}: ${detail}`);
    this.name = "HermesApiError";
  }
}

async function apiFetch<T>(
  path: string,
  opts: {
    method?: string;
    body?: unknown;
    schema?: Zod.ZodType<T>;
  } = {},
): Promise<T> {
  const { baseUrl, masterKey } = getConfig();
  const { method = "GET", body, schema } = opts;

  const res = await fetch(`${baseUrl}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${masterKey}`,
      "Content-Type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  // DELETE retorna 204 sem body
  if (res.status === 204) return undefined as T;

  const data = await res.json();

  if (!res.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : JSON.stringify(data?.detail ?? data);
    throw new HermesApiError(res.status, detail);
  }

  // Valida com Zod se schema fornecido
  return schema ? schema.parse(data) : (data as T);
}

// ---------------------------------------------------------------------------
// Client
// ---------------------------------------------------------------------------
export const hermesClient = {
  // ========== Health ==========
  async health(): Promise<HealthResponse> {
    return apiFetch("/health", {
      schema: HealthResponseSchema,
    });
  },

  // ========== Instances ==========

  /** Cria instancia Hermes para um tenant (chamado apos signup/pagamento). */
  async createInstance(req: CreateInstanceRequest): Promise<InstanceResponse> {
    return apiFetch("/v1/instances", {
      method: "POST",
      body: req,
      schema: InstanceResponseSchema,
    });
  },

  /** Lista todas as instancias. Filtra por tenant_id opcionalmente. */
  async listInstances(tenantId?: string): Promise<ListInstancesResponse> {
    const qs = tenantId ? `?tenant_id=${encodeURIComponent(tenantId)}` : "";
    return apiFetch(`/v1/instances${qs}`, {
      schema: ListInstancesResponseSchema,
    });
  },

  /** Detalhes de uma instancia. */
  async getInstance(instanceId: string): Promise<InstanceResponse> {
    return apiFetch(`/v1/instances/${encodeURIComponent(instanceId)}`, {
      schema: InstanceResponseSchema,
    });
  },

  /** Atualiza plano, modelo ou display_name. */
  async updateInstance(
    instanceId: string,
    updates: Partial<{ plan: string; model: string; display_name: string }>,
  ): Promise<InstanceResponse> {
    return apiFetch(`/v1/instances/${encodeURIComponent(instanceId)}`, {
      method: "PATCH",
      body: updates,
      schema: InstanceResponseSchema,
    });
  },

  /** Suspende (nao pagou / billing). */
  async suspendInstance(instanceId: string): Promise<InstanceResponse> {
    return apiFetch(
      `/v1/instances/${encodeURIComponent(instanceId)}/suspend`,
      {
        method: "POST",
        schema: InstanceResponseSchema,
      },
    );
  },

  /** Reativa (pagou). */
  async resumeInstance(instanceId: string): Promise<InstanceResponse> {
    return apiFetch(`/v1/instances/${encodeURIComponent(instanceId)}/resume`, {
      method: "POST",
      schema: InstanceResponseSchema,
    });
  },

  /** Exclui (soft ou permanente). */
  async deleteInstance(
    instanceId: string,
    permanent = false,
  ): Promise<void> {
    const qs = permanent ? "?permanent=true" : "";
    return apiFetch(
      `/v1/instances/${encodeURIComponent(instanceId)}${qs}`,
      { method: "DELETE" },
    );
  },

  // ========== Usage ==========

  /** Consumo (tokens, custo) de uma instancia. */
  async getUsage(instanceId: string): Promise<UsageResponse> {
    return apiFetch(
      `/v1/instances/${encodeURIComponent(instanceId)}/usage`,
      { schema: UsageResponseSchema },
    );
  },
};

export { HermesApiError };
export type { InstanceResponse, ListInstancesResponse, UsageResponse };
