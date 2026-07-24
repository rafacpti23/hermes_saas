/**
 * Papi Hermes MCP Server
 *
 * Expõe 7 tools pro Codex invocar durante desenvolvimento do Papi.
 *
 * Roda em processo SEPARADO do FastAPI pra evitar conflitos de imports.
 * Aí o Codex pluga via HTTP+SSE (remoto) ou stdio (local).
 *
 * Config no Codex (local ~/.codex/config.toml):
 *   [mcp_servers.papi-hermes]
 *   command = "node"
 *   args = ["/Users/voce/projetos/papi-hermes-orchestrator/mcp-server/dist/index.js"]
 *   env = { ORCHESTRATOR_URL = "http://localhost:8000", MASTER_KEY = "sk-orc-..." }
 *
 * Em produção (remoto):
 *   [mcp_servers.papi-hermes]
 *   url = "https://mcp.papi.api.br/mcp"
 *   headers = { Authorization = "Bearer sk-mcp-..." }
 */

import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
  ServerCapabilities,
} from '@modelcontextprotocol/sdk/types.js';
import { Hermes } from '@papi/hermes-sdk';

const ORCHESTRATOR_URL = process.env.ORCHESTRATOR_URL || 'http://localhost:8000';
const MASTER_KEY = process.env.MASTER_KEY || '';

if (!MASTER_KEY) {
  console.error('[mcp] ERRO: MASTER_KEY não setada');
  process.exit(1);
}

const hermes = new Hermes({ baseUrl: ORCHESTRATOR_URL, apiKey: MASTER_KEY });

const server = new Server(
  {
    name: 'papi-hermes-mcp',
    version: '0.1.0',
  },
  {
    capabilities: {
      tools: {},
    } satisfies ServerCapabilities,
  } as ServerCapabilities,
);

// ── Ferramentas expostas ─────────────────────────────────────────────────────

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: 'create_hermes_instance',
      description:
        'Cria uma instância Hermes Agent para um tenant do Papi. ' +
        'Cria sub-key no OmniRoute com budget do plano e sobe container Docker. ' +
        'Retorna instance_id, api_url, api_key e status da instância. ' +
        '⚠️ Confirme com o usuário antes de executar.',
      inputSchema: {
        type: 'object',
        properties: {
          tenant_id: {
            type: 'string',
            description: 'ID do tenant no Papi (string)',
          },
          plan: {
            type: 'string',
            enum: ['free', 'pro', 'business'],
            description: "Plano do tenant. 'free' | 'pro' | 'business'",
          },
        },
        required: ['tenant_id', 'plan'],
      },
    },
    {
      name: 'list_hermes_instances',
      description:
        'Lista instâncias Hermes de um tenant com status, plano e container. ' +
        'Se tenant_id for vazio, lista todas.',
      inputSchema: {
        type: 'object',
        properties: {
          tenant_id: {
            type: 'string',
            description: 'Filtrar por tenant (opcional)',
          },
        },
      },
    },
    {
      name: 'get_hermes_instance',
      description:
        'Pega detalhes de uma instância específica pelo instance_id (nome do container Docker).',
      inputSchema: {
        type: 'object',
        properties: {
          instance_id: {
            type: 'string',
            description: "Nome do container Docker, ex: 'hermes-abc123-x7y2'",
          },
        },
        required: ['instance_id'],
      },
    },
    {
      name: 'suspend_hermes_instance',
      description:
        'Suspende uma instância (para o container Docker). ' +
        'Use quando cliente não pagou ou pra manutenção. ' +
        '⚠️ Confirme com o usuário antes de executar.',
      inputSchema: {
        type: 'object',
        properties: {
          instance_id: {
            type: 'string',
            description: 'Nome do container Docker',
          },
          reason: {
            type: 'string',
            description: 'Motivo da suspensão (opcional, pra auditoria)',
          },
        },
        required: ['instance_id'],
      },
    },
    {
      name: 'resume_hermes_instance',
      description: 'Reativa uma instância suspensa. Container volta a rodar.',
      inputSchema: {
        type: 'object',
        properties: {
          instance_id: {
            type: 'string',
            description: 'Nome do container Docker',
          },
        },
        required: ['instance_id'],
      },
    },
    {
      name: 'delete_hermes_instance',
      description:
        'Suspende (soft) ou destrói definitivamente (permanent=true) uma instância. ' +
        'permanent=true remove container, volume Docker e sub-key do OmniRoute. ' +
        '⚠️ Confirme com o usuário antes de executar — ação irreversível.',
      inputSchema: {
        type: 'object',
        properties: {
          instance_id: {
            type: 'string',
            description: 'Nome do container Docker',
          },
          permanent: {
            type: 'boolean',
            description: 'true = destrói definitivamente (default: false)',
          },
        },
        required: ['instance_id'],
      },
    },
    {
      name: 'get_hermes_instance_usage',
      description:
        'Lê usage atual de uma instância (tokens consumidos, custo em USD, ' +
        'número de requests). Dados vêm do OmniRoute.',
      inputSchema: {
        type: 'object',
        properties: {
          instance_id: {
            type: 'string',
            description: 'Nome do container Docker',
          },
        },
        required: ['instance_id'],
      },
    },
    {
      name: 'health_check_orchestrator',
      description:
        'Verifica saúde do orquestrador, Docker e OmniRoute. ' +
        'Retorna contagem de instâncias totais e em execução.',
      inputSchema: {
        type: 'object',
        properties: {},
      },
    },
    {
      name: 'connect_telegram_channel',
      description:
        'Conecta um bot Telegram a uma instância Hermes. ' +
        'Valida o token via getMe antes de salvar. ' +
        '⚠️ Confirme com o usuário antes de executar.',
      inputSchema: {
        type: 'object',
        properties: {
          instance_id: {
            type: 'string',
            description: 'Nome do container Docker',
          },
          bot_token: {
            type: 'string',
            description: 'Token do bot Telegram (ex: 123456:ABC-DEF...)',
          },
        },
        required: ['instance_id', 'bot_token'],
      },
    },
  ],
}));

// ── Handler principal ─────────────────────────────────────────────────────────

server.setRequestHandler(CallToolRequestSchema, async (req) => {
  try {
    switch (req.params.name) {
      case 'create_hermes_instance': {
        const { tenant_id, plan } = req.params.arguments as {
          tenant_id: string;
          plan: 'free' | 'pro' | 'business';
        };
        const result = await hermes.instances.create({ tenantId: tenant_id, plan });
        return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
      }

      case 'list_hermes_instances': {
        const { tenant_id } = (req.params.arguments || {}) as { tenant_id?: string };
        const result = await hermes.instances.list(tenant_id);
        return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
      }

      case 'get_hermes_instance': {
        const { instance_id } = req.params.arguments as { instance_id: string };
        const result = await hermes.instances.get(instance_id);
        return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
      }

      case 'suspend_hermes_instance': {
        const { instance_id, reason } = (req.params.arguments || {}) as {
          instance_id: string;
          reason?: string;
        };
        const result = await hermes.instances.suspend(instance_id);
        return {
          content: [{ type: 'text', text: `Instância suspensa: ${JSON.stringify(result)}` }],
        };
      }

      case 'resume_hermes_instance': {
        const { instance_id } = req.params.arguments as { instance_id: string };
        const result = await hermes.instances.resume(instance_id);
        return {
          content: [{ type: 'text', text: `Instância reativada: ${JSON.stringify(result)}` }],
        };
      }

      case 'delete_hermes_instance': {
        const { instance_id, permanent } = (req.params.arguments || {}) as {
          instance_id: string;
          permanent?: boolean;
        };
        await hermes.instances.delete(instance_id, permanent ?? false);
        return {
          content: [
            {
              type: 'text',
              text: permanent
                ? `Instância ${instance_id} destruída permanentemente.`
                : `Instância ${instance_id} suspensa (soft delete).`,
            },
          ],
        };
      }

      case 'get_hermes_instance_usage': {
        const { instance_id } = req.params.arguments as { instance_id: string };
        const result = await hermes.instances.getUsage(instance_id);
        return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
      }

      case 'health_check_orchestrator': {
        const result = await hermes.health.check();
        return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
      }

      case 'connect_telegram_channel': {
        const { instance_id, bot_token } = req.params.arguments as {
          instance_id: string;
          bot_token: string;
        };
        const result = await hermes.channels.connect(instance_id, {
          channel: 'telegram',
          credentials: { token: bot_token },
        });
        return { content: [{ type: 'text', text: JSON.stringify(result, null, 2) }] };
      }

      default:
        return {
          content: [{ type: 'text', text: `Tool '${req.params.name}' não encontrada.` }],
          isError: true,
        };
    }
  } catch (err: any) {
    const msg = err?.message || JSON.stringify(err) || 'erro desconhecido';
    return { content: [{ type: 'text', text: `Erro: ${msg}` }], isError: true };
  }
});

// ── Stdio transport (padrão) ────────────────────────────────────────────────
const transport = process.env.MCP_TRANSPORT || 'stdio';

if (transport === 'http') {
  // Roda como HTTP+SSE (pra produção / Codex remoto)
  import('@modelcontextprotocol/sdk/server/streamableHttp.js').then(
    ({ StreamableHTTPServerTransport }) => {
      const { isObject } = await import('iterablefu');
      const httpTransport = new StreamableHTTPServerTransport({
        sessionIdGenerator: () => crypto.randomUUID(),
      });
      server.connect(httpTransport);
      const port = parseInt(process.env.MCP_PORT || '8765');
      httpTransport.startServer?.(port);
      console.log(`[mcp] HTTP server listening on port ${port}`);
    },
  );
} else {
  // Roda como stdio (padrão local)
  import('@modelcontextprotocol/sdk/server/stdio.js').then(
    ({ StdioServerTransport }) => {
      const stdioTransport = new StdioServerTransport();
      server.connect(stdioTransport);
      stdioTransport.start?.();
      console.log('[mcp] stdio server started');
    },
  );
}
