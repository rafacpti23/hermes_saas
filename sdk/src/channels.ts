import { HermesClient } from './client';
import type {
  ConnectChannelParams,
  ChannelInfo,
  ChannelType,
} from './webhooks';

export class ChannelsAPI {
  constructor(private client: HermesClient) {}

  /** Lista canais conectados de uma instância. */
  async list(instanceId: string): Promise<ChannelInfo[]> {
    return this.client.get<ChannelInfo[]>(`/v1/instances/${instanceId}/channels`);
  }

  /** Conecta um canal (telegram/whatsapp/discord/slack). */
  async connect(instanceId: string, params: ConnectChannelParams): Promise<ChannelInfo> {
    return this.client.post<ChannelInfo>(`/v1/instances/${instanceId}/channels`, {
      channel: params.channel,
      credentials: params.credentials,
    });
  }

  /** Desconecta um canal. */
  async disconnect(instanceId: string, channel: ChannelType): Promise<void> {
    await this.client.delete(`/v1/instances/${instanceId}/channels/${channel}`);
  }

  /** Pega QR code atual do WhatsApp (pra user escanear). */
  async getWhatsappQr(instanceId: string): Promise<ChannelInfo> {
    return this.client.get<ChannelInfo>(
      `/v1/instances/${instanceId}/channels/whatsapp/qr`
    );
  }
}
