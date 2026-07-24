# Papi Hermes Orchestrator

Provisiona e gerencia instâncias **Hermes Agent** por tenant do seu SaaS Papi.

Cada cliente do Papi que comprar um agente Hermes recebe:

- 🐳 Um **container Docker** isolado com Hermes Agent rodando
- 🔑 Uma **sub-key no seu OmniRoute** com budget e rate limit do plano dele
- 🌐 Uma **URL pública** (`https://agent-{tenant}.papi.api.br`) com API OpenAI-compatible
- 💬 Acesso a **chat, canais (Telegram, WhatsApp, Discord, Slack)** via dashboard Papi
- ⏸️ **Suspensão automática** se deixar de pagar (via webhook Asaas)

---

## Arquitetura

```
┌──────────────────────────────────────────────────────────┐
│ Cliente acessa papi.api.br/agents                        │
│ - Vê lista de instâncias dele                            │
│ - Clica "criar" → Asaas cobra → webhook cria instância   │
└────────────────────┬─────────────────────────────────────┘
                     │ Bearer token
┌────────────────────▼─────────────────────────────────────┐
│ Supabase Edge Function (BFF)                             │
│ - Autentica usuário                                      │
│ - Chama orquestrador                                     │
└────────────────────┬─────────────────────────────────────┘
                     │ master key
┌────────────────────▼─────────────────────────────────────┐
│ Orquestrador (FastAPI) — roda na sua VPS                │
│                                                          │
│  POST /v1/instances  → cria sub-key OmniRoute + container│
│  POST /v1/instances/{id}/suspend → para container       │
│  POST /v1/instances/{id}/resume → reinicia              │
│  POST /v1/instances/{id}/channels → conecta Telegram/    │
│                                      WhatsApp/etc        │
│  GET  /v1/instances/{id}/usage → lê tokens e custo      │
│  POST /v1/webhooks/asaas → reage a pagamento             │
│  POST /v1/webhooks/omniroute → reage a estouro de budget │
└────────────────────┬─────────────────────────────────────┘
                     │ Docker SDK
┌────────────────────▼─────────────────────────────────────┐
│ Containers Hermes (1 por tenant)                         │
│ - nousresearch/hermes-agent:stable                       │
│ - API OpenAI-compat em :8642                             │
│ - Sub-key do OmniRoute injetada no .env                  │
└────────────────────┬─────────────────────────────────────┘
                     │ HTTPS
┌────────────────────▼─────────────────────────────────────┐
│ OmniRoute (ai.ramelseg.com.br) — seu                    │
│ - Roteia LLM (Anthropic, OpenAI, etc)                   │
│ - Sub-key por tenant com budget + rate limit             │
└──────────────────────────────────────────────────────────┘
```

---

## Quick start

### 1. Pré-requisitos

- Docker + Docker Compose na VPS
- OmniRoute rodando em `ai.ramelseg.com.br` (ou outro domínio)
- Projeto Supabase com URL + service role key
- Conta Asaas com webhook configurado

### 2. Configure o OmniRoute

1. Acesse `https://ai.ramelseg.com.br`
2. Vá em **Dashboard → API Manager → New Key**
3. Crie uma key com **Scope: manage** — copie o valor (`sk-or-...`)

### 3. Configure o schema no Supabase

1. Abra o SQL editor do seu projeto Papi
2. Cole o conteúdo de `docs/supabase_schema.sql`
3. Rode — vai criar 3 tabelas: `hermes_instances`, `hermes_channels`, `hermes_audit_log`

### 4. Suba o orquestrador

```bash
# clone e entre
git clone <seu-repo> papi-orchestrator
cd papi-orchestrator

# copie as envs
cp .env.example .env
nano .env   # preencha:
            #   ORCHESTRATOR_MASTER_KEY=<openssl rand -hex 32>
            #   OMNIROUTE_BASE_URL=https://ai.ramelseg.com.br
            #   OMNIROUTE_MANAGE_KEY=<sua key manage>
            #   SUPABASE_URL=https://xxxxx.supabase.co
            #   SUPABASE_SERVICE_ROLE_KEY=eyJ...
            #   ASAAS_WEBHOOK_SECRET=<sua secret>
            #   MCP_MASTER_TOKEN=<openssl rand -hex 32>

# build + up
docker compose up -d --build

# check
curl -H "Authorization: Bearer $ORCHESTRATOR_MASTER_KEY" http://localhost:8000/health
# esperado: {"status":"ok","orchestrator":"papi-hermes-orchestrator",...}
```

### 5. Configure DNS wildcard

Para os tenants terem URLs públicas tipo `agent-abc123.papi.api.br`:

1. Crie um registro DNS wildcard no seu domínio:
   ```
   *.papi.api.br → IP da VPS
   ```
2. Configure Caddy ou Nginx pra rotear baseado no subdomínio:
   ```caddy
   agent-*.papi.api.br {
       reverse_proxy localhost:8642  # ou a porta específica do tenant
   }
   ```
   (a porta específica do tenant vem no response do `POST /v1/instances`)

3. TLS automático via Caddy (Let's Encrypt).

### 6. Configure webhook no Asaas

1. Painel Asaas → Configurações → Webhooks → Novo webhook
2. URL: `https://orchestrator.papi.api.br/v1/webhooks/asaas`
3. Eventos: marque **todos** os de pagamento (`PAYMENT_RECEIVED`, `PAYMENT_OVERDUE`, etc)

### 7. Integre o SDK no Papi

No seu projeto Papi (React+Vite+Supabase):

```bash
npm install file:../hermes-orchestrator/sdk
# ou publique: npm publish --access restricted
```

```typescript
import { Hermes } from '@papi/hermes-sdk';

const hermes = new Hermes({
  baseUrl: import.meta.env.VITE_HERMES_ORCHESTRATOR_URL,
  apiKey: import.meta.env.VITE_HERMES_MASTER_KEY,
});
```

Pra não expor a master key no frontend, crie uma **Edge Function no Supabase** que faz proxy (exemplo em `sdk/README.md`).

---

## Planos

| Plano | Preço sugerido | RPM | Budget/dia | Memória | CPUs | Modelos |
|---|---|---|---|---|---|---|
| `free` | R$ 0 | 10 | $1 | 1GB | 1.0 | haiku, gpt-4o-mini |
| `pro` | R$ 49 | 60 | $10 | 2GB | 1.5 | sonnet, gpt-4o, gemini |
| `business` | R$ 199 | 300 | $50 | 4GB | 2.5 | qualquer |

Edite em `app/core/plans.py` pra ajustar.

---

## Endpoints principais

| Método | Path | Descrição |
|---|---|---|
| `POST` | `/v1/instances` | Cria instância pro tenant |
| `GET` | `/v1/instances?tenant_id=X` | Lista instâncias |
| `GET` | `/v1/instances/{id}` | Detalhe |
| `PATCH` | `/v1/instances/{id}` | Atualiza plano/modelo |
| `POST` | `/v1/instances/{id}/suspend` | Suspende |
| `POST` | `/v1/instances/{id}/resume` | Reativa |
| `DELETE` | `/v1/instances/{id}?permanent=true` | Deleta |
| `GET` | `/v1/instances/{id}/usage` | Tokens e custo |
| `POST` | `/v1/instances/{id}/channels` | Conecta Telegram/WhatsApp/etc |
| `GET` | `/v1/instances/{id}/channels` | Lista canais |
| `DELETE` | `/v1/instances/{id}/channels/{tipo}` | Desconecta |
| `GET` | `/v1/instances/{id}/channels/whatsapp/qr` | QR do WhatsApp |
| `POST` | `/v1/webhooks/asaas` | Recebe eventos do Asaas |
| `POST` | `/v1/webhooks/omniroute` | Recebe alertas de budget |

Documentação interativa (Swagger): `http://localhost:8000/docs`

---

## MCP Server (Codex pluga)

O orquestrador também expõe um **MCP server HTTP** (porta 8765) com 7 tools que o Codex pode invocar:

- `create_hermes_instance`
- `list_hermes_instances`
- `suspend_hermes_instance`
- `resume_hermes_instance`
- `delete_hermes_instance`
- `get_hermes_instance_usage`
- `health_check_orchestrator`

Pra plugar no Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.papi-hermes]
url = "https://mcp.papi.api.br/mcp"
headers = { Authorization = "Bearer ${MCP_MASTER_TOKEN}" }
```

Aí você pode pedir:

> "Codex, adiciona uma página `/agents` no painel Papi listando as instâncias do tenant logado, com botão de criar e suspender."

E o Codex invoca as tools automaticamente pra gerar o código.

---

## Estrutura do projeto

```
hermes-orchestrator/
├── app/
│   ├── main.py              # FastAPI app
│   ├── auth.py              # Master key
│   ├── models.py            # Pydantic
│   ├── mcp_server.py        # FastMCP server
│   ├── api/
│   │   ├── instances.py     # CRUD de instâncias
│   │   ├── channels.py      # Telegram, WhatsApp...
│   │   ├── webhooks.py      # Asaas, OmniRoute
│   │   └── health.py
│   └── core/
│       ├── docker_mgr.py    # Docker SDK
│       ├── omniroute.py     # Cliente HTTP
│       ├── supabase_log.py  # Logger
│       ├── plans.py         # Tiers
│       └── channels/
│           ├── telegram.py
│           └── whatsapp.py  # usa Papi API
├── sdk/                     # TypeScript SDK pro Papi
│   ├── src/
│   └── package.json
├── tests/
├── docs/
│   ├── supabase_schema.sql
│   ├── DEPLOY.md
│   └── ARCHITECTURE.md
├── scripts/
│   └── entrypoint.sh
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

---

## Segurança

- ✅ Master key via `Authorization: Bearer ...` (HTTPS obrigatório em prod)
- ✅ Containers rodam read-only, sem `privilege escalation`, caps dropadas
- ✅ Limites de CPU/memória por plano
- ✅ `no-new-privileges` em todos os containers
- ✅ Sandbox interno do Hermes (terminal backend = docker)
- ✅ Cada tenant = 1 sub-key do OmniRoute com budget isolado
- ✅ Asaas + webhook validam identidade antes de suspender/reativar
- ⚠️ Em prod, **NÃO exponha a porta 8000 publicamente** — passe só pelo Supabase Edge Function via Tailscale/VPN ou IP allowlist

---

## Próximos passos

- [ ] Reverse proxy com Caddy (template em `docs/DEPLOY.md`)
- [ ] Healthcheck proativo (cron a cada 30s restart unhealthy)
- [ ] Métricas Prometheus
- [ ] Auto-scale com K3s quando passar de 30 tenants
- [ ] UI no Papi com React + shadcn
- [ ] Suporte a mais canais (Teams, Signal, etc)

---

## Licença

MIT
