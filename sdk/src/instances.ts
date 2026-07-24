import { HermesClient } from './client';
import type {
  CreateInstanceParams,
  UpdateInstanceParams,
  HermesInstance,
  ListInstancesResponse,
  UsageInfo,
} from './webhooks';

export class InstancesAPI {
  constructor(private client: HermesClient) {}

  /** Cria uma nova instância Hermes pro tenant. */
  async create(params: CreateInstanceParams): Promise<HermesInstance> {
    return this.client.post<HermesInstance>('/v1/instances', {
      tenant_id: params.tenantId,
      plan: params.plan,
      display_name: params.displayName,
    });
  }

  /** Lista instâncias, opcionalmente filtrando por tenant. */
  async list(tenantId?: string): Promise<HermesInstance[]> {
    const qs = tenantId ? `?tenant_id=${encodeURIComponent(tenantId)}` : '';
    const res = await this.client.get<ListInstancesResponse>(`/v1/instances${qs}`);
    return res.instances;
  }

  /** Pega uma instância específica. */
  async get(instanceId: string): Promise<HermesInstance> {
    return this.client.get<HermesInstance>(`/v1/instances/${instanceId}`);
  }

  /** Atualiza plano, modelo ou display name. */
  async update(instanceId: string, params: UpdateInstanceParams): Promise<HermesInstance> {
    return this.client.patch<HermesInstance>(`/v1/instances/${instanceId}`, {
      plan: params.plan,
      display_name: params.displayName,
      model: params.model,
    });
  }

  /** Suspende a instância (cliente não pagou, manual, etc). */
  async suspend(instanceId: string): Promise<HermesInstance> {
    return this.client.post<HermesInstance>(`/v1/instances/${instanceId}/suspend`);
  }

  /** Reativa instância suspensa. */
  async resume(instanceId: string): Promise<HermesInstance> {
    return this.client.post<HermesInstance>(`/v1/instances/${instanceId}/resume`);
  }

  /** Deleta instância. permanent=true destrói container, volume e sub-key do OmniRoute. */
  async delete(instanceId: string, permanent: boolean = false): Promise<void> {
    const qs = permanent ? '?permanent=true' : '';
    await this.client.delete(`/v1/instances/${instanceId}${qs}`);
  }

  /** Lê uso atual (tokens, custo). */
  async getUsage(instanceId: string): Promise<UsageInfo> {
    return this.client.get<UsageInfo>(`/v1/instances/${instanceId}/usage`);
  }
}
