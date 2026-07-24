/**
 * Papi Cloud — Server Functions para Hermes Orchestrator.
 *
 * Rodam APENAS no server (Nitro). A MASTER_KEY nunca vaza pro client.
 * Use com TanStack Query no client via createServerFn().
 *
 * Exemplo de uso no component React:
 *
 *   import { useQuery, useMutation } from "@tanstack/react-query";
 *   import { listHermesInstances, createHermesInstance } from "~/server/hermes";
 *
 *   // Na page:
 *   const { data } = useQuery({
 *     queryKey: ["hermes-instances", userId],
 *     queryFn: () => listHermesInstances({ tenantId: userId }),
 *   });
 *
 *   const create = useMutation({
 *     mutationFn: createHermesInstance,
 *     onSuccess: () => queryClient.invalidateQueries({ queryKey: ["hermes-instances"] }),
 *   });
 */
import { createServerFn } from "@tanstack/react-start/server";
import { hermesClient, HermesApiError } from "~/lib/hermes/client";
import type { InstanceResponse, UsageResponse } from "~/lib/hermes/schemas";

// ---------------------------------------------------------------------------
// Server Functions (correm no Nitro, nao no browser)
// ---------------------------------------------------------------------------

/**
 * Lista instancias do tenant. O tenantId normalmente e o user.id do Supabase.
 */
export const listHermesInstances = createServerFn({ method: "GET" })
  .validator((input: { tenantId?: string }) => input)
  .handler(async ({ data }): Promise<InstanceResponse[]> => {
    const res = await hermesClient.listInstances(data.tenantId);
    return res.instances;
  });

/**
 * Cria uma instancia para o usuario que acabou de assinar.
 */
export const createHermesInstance = createServerFn({ method: "POST" })
  .validator(
    (input: { tenantId: string; plan: "free" | "pro" | "business" }) => input,
  )
  .handler(async ({ data }): Promise<InstanceResponse> => {
    return hermesClient.createInstance({
      tenant_id: data.tenantId,
      plan: data.plan,
    });
  });

/**
 * Detalhes de uma instancia (com dashboard_url, dashboard_user, dashboard_password).
 */
export const getHermesInstance = createServerFn({ method: "GET" })
  .validator((input: { instanceId: string }) => input)
  .handler(async ({ data }): Promise<InstanceResponse> => {
    return hermesClient.getInstance(data.instanceId);
  });

/**
 * Suspende instancia (billing: nao pagou).
 */
export const suspendHermesInstance = createServerFn({ method: "POST" })
  .validator((input: { instanceId: string }) => input)
  .handler(async ({ data }): Promise<InstanceResponse> => {
    return hermesClient.suspendInstance(data.instanceId);
  });

/**
 * Reativa instancia (billing: pagou).
 */
export const resumeHermesInstance = createServerFn({ method: "POST" })
  .validator((input: { instanceId: string }) => input)
  .handler(async ({ data }): Promise<InstanceResponse> => {
    return hermesClient.resumeInstance(data.instanceId);
  });

/**
 * Upgrade/downgrade de plano.
 */
export const updateHermesInstance = createServerFn({ method: "POST" })
  .validator(
    (input: {
      instanceId: string;
      plan?: string;
      model?: string;
      displayName?: string;
    }) => input,
  )
  .handler(async ({ data }): Promise<InstanceResponse> => {
    return hermesClient.updateInstance(data.instanceId, {
      plan: data.plan,
      model: data.model,
      display_name: data.displayName,
    });
  });

/**
 * Exclui instancia (soft delete por padrao, permanent=true pra hard).
 */
export const deleteHermesInstance = createServerFn({ method: "POST" })
  .validator(
    (input: { instanceId: string; permanent?: boolean }) => input,
  )
  .handler(async ({ data }): Promise<void> => {
    await hermesClient.deleteInstance(data.instanceId, data.permanent);
  });

/**
 * Consumo (tokens, custo).
 */
export const getHermesUsage = createServerFn({ method: "GET" })
  .validator((input: { instanceId: string }) => input)
  .handler(async ({ data }): Promise<UsageResponse> => {
    return hermesClient.getUsage(data.instanceId);
  });
