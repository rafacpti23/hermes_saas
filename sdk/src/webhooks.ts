/**
 * @papi/hermes-sdk
 * SDK TypeScript para o Papi Hermes Orchestrator
 *
 * Exemplo:
 *   import { Hermes } from '@papi/hermes-sdk';
 *   const hermes = new Hermes({
 *     baseUrl: process.env.HERMES_ORCHESTRATOR_URL!,
 *     apiKey: process.env.HERMES_MASTER_KEY!,
 *   });
 *   const instance = await hermes.instances.create({
 *     tenantId: 'tenant-123',
 *     plan: 'free',
 *   });
 */

// ── Tipos ────────────────────────────────────────────────────────────────────
export type Plan = 'free' | 'pro' | 'business';
export type InstanceStatus = 'provisioning' | 'active' | 'suspended' | 'deleted';
export type ChannelType = 'telegram' | 'whatsapp' | 'discord' | 'slack';

export interface CreateInstanceParams {
  tenantId: string;
  plan: Plan;
  displayName?: string;
}

export interface UpdateInstanceParams {
  plan?: Plan;
  displayName?: string;
  model?: string;
}

export interface HermesInstance {
  instanceId: string;
  tenantId: string;
  containerName: string;
  port: number;
  apiUrl: string;
  apiKey: string;
  plan: Plan;
  status: InstanceStatus;
  model?: string;
  createdAt: string;
  omnirouteKeyId: string;
}

export interface ListInstancesResponse {
  instances: HermesInstance[];
}

export interface ConnectChannelParams {
  channel: ChannelType;
  credentials: Record<string, string>;
}

export interface ChannelInfo {
  instanceId: string;
  channel: ChannelType;
  status: string;
  connectedAt?: string;
  metadata: Record<string, any>;
}

export interface UsageInfo {
  instanceId: string;
  plan: Plan;
  periodStart: string;
  periodEnd: string;
  tokensIn: number;
  tokensOut: number;
  costUsd: number;
  requestCount: number;
}

export interface HealthInfo {
  status: string;
  orchestrator: string;
  dockerOk: boolean;
  omnirouteOk: boolean;
  instancesCount: number;
}

// ── Cliente HTTP ─────────────────────────────────────────────────────────────
export { HermesClient, HermesHttpError } from './client';
export { InstancesAPI } from './instances';
export { ChannelsAPI } from './channels';

// ── Hermes (classe principal) ────────────────────────────────────────────────
import { HermesClient } from './client';
import { InstancesAPI } from './instances';
import { ChannelsAPI } from './channels';

export class Hermes {
  /** Operações com instâncias Hermes */
  readonly instances = new InstancesAPI(this._client);

  /** Operações com canais (Telegram, WhatsApp, etc) */
  readonly channels = new ChannelsAPI(this._client);

  /** Health check do orquestrador */
  readonly health = {
    check: () => this._client.get<HealthInfo>('/health'),
  };

  constructor(config: HermesClient) {
    // Support both HermesClient instance and plain config object
    if (config instanceof HermesClient) {
      this._client = config;
    } else {
      this._client = new HermesClient(config);
    }
  }
}
