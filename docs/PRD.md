# PRD — Papi Hermes Agent SaaS

**Versão:** 1.0  
**Data:** 2026-07-23  
**Autor:** Papi  
**Status:** Rascunho  
**Próxima revisão:** após validação com stakeholders  

---

## 1. Problema

Pequenas e médias empresas brasileiras querem oferecer um **assistente de IA persistente** para seus clientes — um bot que lembra contexto, conecta ao WhatsApp, responde no Telegram, e funciona 24/7 — sem precisar saber programar ou gerenciar infraestrutura.

Hoje, implementar isso exige:
- Contratar um desenvolvedor
- Configurar servidores, modelos, chaves de API
- Lidar com custos de LLM imprevisíveis
- Integrar canais de mensageria manualmente

**Resultado:** barreira alta, projeto caro, manutenção difícil.

---

## 2. Solução

Plataforma SaaS white-label onde qualquer cliente do Papi pode, em minutos, criar uma **instância isolada do Hermes Agent** com:

- 🤖 IA conversacional com memória persistente
- 📱 Conexão com WhatsApp, Telegram, Discord, Slack
- 💳 Cobrança automática por plano (free → pro → business)
- 🔒 Isolamento total entre clientes (container Docker próprio)
- 💰 Controle de custo via sub-key OmniRoute com budget

**Mono-repo dividido em 3 camadas:**

| Camada | Repositório | O que faz |
|---|---|---|
| **Orquestrador** | `hermes-orchestrator` (este repo) | Provisiona containers, gerencia lifecycle, integra OmniRoute + Asaas |
| **SDK + MCP** | `packages/sdk` + `packages/mcp-server` | Interface que o Papi (React) e o Codex consomem |
| **Frontend Papi** | `papi.api.br` (existente) | Dashboard do cliente: chat, conexões, billing |

---

## 3. Visão de produto

> *"Qualquer negócio pode ter um assistente de IA que conhece seu cliente, responde no WhatsApp, e trabalha 24/7 — sem equipe de TI."*

### Princípios de design

1. **Simplicidade radical** — criar um agente leva 3 cliques
2. **Transparência de custo** — cliente sempre sabe o que está gastando
3. **Isolamento total** — o que um cliente faz não afeta os outros
4. **Escalabilidade invisível** — o Papi escala sem o cliente perceber

---

## 4. Usuários

### 4.1 Usuário final (cliente do Papi que compra Hermes)

**Perfil:** dono de pequena empresa, freelancer, agência

**NecESSIDADES:**
- Criar um assistente pra responder clientes no WhatsApp
- Ter um bot que lembra conversas anteriores
- Não quiser pagar se não usar (free tier real)
- Upgrade fácil quando precisar de mais poder

**Fluxo:**
```
Cadastro no Papi → Escolhe plano → Asaas cobra → Instância criada automaticamente → Conecta WhatsApp em 2 min → Pronto
```

### 4.2 Papi (operador)

**Perfil:** time técnico do Papi

**NecESSIDADES:**
- Criar/remover instâncias via API
- Ver uso de cada cliente
- Suspender automaticamente inadimplentes
- Zero manutenção operacional

---

## 5. Funcionalidades

### 5.1 Instâncias

| # | Feature | Prioridade | Descrição |
|---|---|---|---|
| F1 | Criar instância | Must | Após pagamento, container Hermes sobe automaticamente |
| F2 | Listar instâncias | Must | Cliente vê todas as instâncias dele no dashboard |
| F3 | Suspender instância | Must | Para container quando inadimplente ou manualmente |
| F4 | Reativar instância | Must | Volta a funcionar após pagamento |
| F5 | Deletar instância | Must | Destruição permanente (container + volume + sub-key) |
| F6 | Ver usage | Should | Tokens consumidos, custo em USD |
| F7 | Atualizar plano | Should | Upgrade/downgrade via Asaas |
| F8 | Renomear instância | Nice | Display name customizado |

### 5.2 Canais de mensageria

| # | Feature | Prioridade | Descrição |
|---|---|---|---|
| C1 | Telegram | Must | Cliente conecta bot via token; Hermes responde 24/7 |
| C2 | WhatsApp | Must | QR code no dashboard; escaneia do celular; conecta na Papi API |
| C3 | Discord | Should | Bot com token OAuth2 |
| C4 | Slack | Should | App com bot token |
| C5 | Listar canais | Must | Mostra quais canais estão conectados |
| C6 | Desconectar canal | Must | Remove canal sem deletar instância |

### 5.3 Chat do painel

| # | Feature | Prioridade | Descrição |
|---|---|---|---|
| H1 | Chat direto (MVP) | Must | Chat do dashboard mostra espelho do Telegram (histórico do Hermes) |
| H2 | Chat nativo (fase 2) | Should | Chat próprio no dashboard via `/v1/chat/completions` com streaming |
| H3 | Histórico de mensagens | Should | Lista conversas anteriores |
| H4 | Exportar conversa | Nice | Download em PDF/TXT |

### 5.4 Billing

| # | Feature | Prioridade | Descrição |
|---|---|---|---|
| B1 | Checkout Asaas | Must | Cliente paga plano no painel Papi |
| B2 | Webhook Asaas | Must | Orquestrador reage a PAYMENT_RECEIVED, PAYMENT_OVERDUE |
| B3 | Suspensão automática | Must | Container para se não pagar |
| B4 | Reativação automática | Must | Container volta quando paga |
| B5 | Budget alert | Should | Cliente é avisado quando atingir 80% do budget diário |
| B6 | Cobrança de overage | Nice | Cobra excedente de tokens via Asaas |

### 5.5 Configurações do agente

| # | Feature | Prioridade | Descrição |
|---|---|---|---|
| S1 | Escolher modelo | Should | Free = haiku/gpt-4o-mini; Pro = sonnet/gpt-4o; Business = qualquer |
| S2 | Persona (SOUL.md) | Nice | Editar personalidade do agente via dashboard |
| S3 | Tools ativadas | Nice | Ligar/desligar ferramentas (web search, code exec, etc) |
| S4 | Memória | Should | Ver e limpar memória do agente |

---

## 6. Planos e pricing

### 6.1 Planos

| | Free | Pro | Business |
|---|---|---|---|
| **Preço** | R$ 0 | R$ 49/mês | R$ 199/mês |
| **Budget LLM/dia** | $1 | $10 | $50 |
| **RPM (requests/min)** | 10 | 60 | 300 |
| **Memória container** | 1 GB | 2 GB | 4 GB |
| **CPUs** | 1 | 1.5 | 2.5 |
| **Modelos permitidos** | haiku, gpt-4o-mini | sonnet, gpt-4o, gemini | qualquer |
| **Histórico de chat** | 7 dias | 30 dias | 90 dias |
| **Canais conectados** | 1 | 3 | ilimitado |
| **Mensagens simultâneas** | 1 | 5 | 20 |
| **Suporte** | Comunidade | Email | Prioridade |

### 6.2 Estratégia de monetização

**BYOK (traga sua chave):** plano Free permite cliente trazer sua própria chave OmniRoute (sem custo pro Papi).

**Markup em uso:** nos planos pagos, o budget do OmniRoute é menor que o preço cobrado, criando margem.

**Exemplo:**
- Pro cobra R$ 49/mês = ~$8.5 USD
- Budget OmniRoute: $10/dia × 30 = $300/mês deallowance
- Se cliente usa 30% do budget → Papi paga $90, cobra R$ 49 → margem positiva

**Cobrança de overage:** se cliente exceder o budget diário, o OmniRoute bloqueia e o painel mostra "limite atingido". Upgrade pra Business ou plano adicional.

---

## 7. Arquitetura técnica

### 7.1 Stack

| Componente | Tecnologia |
|---|---|
| Orquestrador | Python 3.11 + FastAPI |
| Container runtime | Docker SDK |
| LLM gateway | OmniRoute (self-hosted em `ai.ramelseg.com.br`) |
| Billing | Asaas (webhooks) |
| Banco de metadata | Supabase (Postgres + Edge Functions) |
| Cache/log | Supabase |
| Proxy reverso | Caddy (on-demand TLS) |
| VPN (devops) | Tailscale |
| Frontend | React + Vite + Supabase (papi.api.br — existente) |
| SDK | TypeScript (`@papi/hermes-sdk`) |
| MCP server | FastMCP (HTTP+SSE) |

### 7.2 Fluxo de dados

```
┌─────────────────────────────────────────────────────────────┐
│ papi.api.br (Vercel Free)                                  │
│                                                             │
│  React dashboard ─────────────────────────────────────────► │
│      │                                                      │
│      │ Edge Function BFF                                    │
│      ▼                                                      │
│  Supabase Edge Function ──────────────────────────────────► │
│      │                                                      │
│      │ Bearer ORCHESTRATOR_MASTER_KEY                       │
└──────┼──────────────────────────────────────────────────────┘
       │
       │ HTTPS
       ▼
┌─────────────────────────────────────────────────────────────┐
│ VPS (Hetzner CCX33, 16GB RAM)                              │
│                                                             │
│  ┌─────────────────────┐                                    │
│  │ Orquestrador        │                                    │
│  │ FastAPI :8000       │ ◄─── webhook Asaas                │
│  │ MCP server :8765     │ ◄─── webhook OmniRoute            │
│  └──────────┬──────────┘                                    │
│             │                                                │
│  ┌──────────▼──────────┐                                    │
│  │ Docker Engine        │                                    │
│  │                     │                                    │
│  │ hermes-{t1} :8642   │◄── cliente usa                     │
│  │ hermes-{t2} :8643   │◄── cliente usa                     │
│  │ hermes-{t3} :8644   │◄── cliente usa                     │
│  │ ...                 │                                    │
│  └─────────────────────┘                                    │
└─────────────────────────────────────────────────────────────┘
       │
       │ sub-keys (1 por tenant)
       ▼
┌─────────────────────────────────────────────────────────────┐
│ OmniRoute (ai.ramelseg.com.br — self-hosted)              │
│  Rate limit + budget + roteamento LLM                       │
└─────────────────────────────────────────────────────────────┘
       │
       │ LLM requests
       ▼
OpenAI / Anthropic / Google / etc
```

### 7.3 Modelo de dados (Supabase)

```
hermes_instances
├── instance_id        TEXT PK          "hermes-abc123-x7y2"
├── tenant_id          TEXT             FK → tenants do Papi
├── container_name     TEXT             nome do container Docker
├── volume_name        TEXT             nome do volume Docker
├── port               INT              porta host (8642+N)
├── api_url            TEXT             https://agent-abc.papi.api.br
├── plan               TEXT             "free" | "pro" | "business"
├── model              TEXT             modelo default
├── status             TEXT             "provisioning" | "active" | "suspended" | "deleted"
├── omniroute_key_id   TEXT             ID da sub-key no OmniRoute
├── created_at         TIMESTAMPTZ
├── updated_at         TIMESTAMPTZ
└── suspended_at       TIMESTAMPTZ

hermes_channels
├── instance_id        TEXT FK          → hermes_instances
├── channel            TEXT             "telegram" | "whatsapp" | "discord" | "slack"
├── status             TEXT             "pending" | "connected" | "disconnected" | "error"
├── metadata           JSONB            {"bot_token": "...", "bot_username": "..."}
├── connected_at       TIMESTAMPTZ
└── disconnected_at    TIMESTAMPTZ

hermes_audit_log
├── event_type         TEXT             "instance.created", "channel.connected"...
├── tenant_id          TEXT
├── instance_id        TEXT
├── payload            JSONB
└── created_at         TIMESTAMPTZ
```

### 7.4 API do orquestrador

**Base URL:** `https://orchestrator.papi.api.br`  
**Auth:** `Authorization: Bearer {ORCHESTRATOR_MASTER_KEY}`  
**Docs:** `https://orchestrator.papi.api.br/docs`

| Método | Path | Descrição |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/v1/instances` | Criar instância |
| `GET` | `/v1/instances` | Listar instâncias |
| `GET` | `/v1/instances/{id}` | Detalhe |
| `PATCH` | `/v1/instances/{id}` | Atualizar plano/modelo |
| `POST` | `/v1/instances/{id}/suspend` | Suspender |
| `POST` | `/v1/instances/{id}/resume` | Reativar |
| `DELETE` | `/v1/instances/{id}` | Deletar (soft) |
| `DELETE` | `/v1/instances/{id}?permanent=true` | Deletar (hard) |
| `GET` | `/v1/instances/{id}/usage` | Ver usage |
| `GET` | `/v1/instances/{id}/channels` | Listar canais |
| `POST` | `/v1/instances/{id}/channels` | Conectar canal |
| `DELETE` | `/v1/instances/{id}/channels/{tipo}` | Desconectar |
| `GET` | `/v1/instances/{id}/channels/whatsapp/qr` | QR WhatsApp |
| `POST` | `/v1/webhooks/asaas` | Webhook Asaas |
| `POST` | `/v1/webhooks/omniroute` | Webhook budget |

---

## 8. Segurança

### 8.1 Isolamento de tenants

| Camada | Mecanismo |
|---|---|
| Processo | 1 container Docker por tenant (namespaces isolados) |
| Filesystem | Volume Docker dedicado por tenant (`hermes-data-{tenant_id}`) |
| Rede | Cada container em porta diferente (firewall controla acesso) |
| Memória | Limite de RAM por plano via cgroups |
| CPU | Limite de CPU por plano |
| LLM | Sub-key OmniRoute isolada com budget próprio |

### 8.2 Containers (hardening)

```yaml
read_only: true           # root filesystem só leitura
cap_drop: ALL            # remove todas as capabilities
security_opt:
  - no-new-privileges     # sem privilege escalation
tmpfs: /tmp:size=512m     # /tmp em memória, sem escrita em disco
mem_limit: 1g             # por plano
nano_cpus: 1000000000      # 1 CPU
```

### 8.3 Autenticação

| Camada | Mecanismo |
|---|---|
| Orquestrador → Papi | Bearer token (ORCHESTRATOR_MASTER_KEY) via Supabase Edge Function |
| Orquestrador → OmniRoute | Bearer token (OMNIROUTE_MANAGE_KEY) |
| Hermes → LLM | Sub-key por tenant (OPENROUTER_API_KEY injetada) |
| Cliente → Hermes | Bearer token único por instância (API_SERVER_KEY) |
| Asaas → Orquestrador | HMAC signature + secret |

### 8.4 Rede

- Porta 8000 (FastAPI) **não exposta publicamente** — só via Supabase Edge Function
- Porta 8765 (MCP) **não exposta** — acesso via token
- Containers Hermes **não expostos diretamente** — Caddy roteia via subdomínio + auth
- Tailscale VPN para acesso devops

---

## 9. Fluxos de usuário

### 9.1 Fluxo happy path

```
1. Cliente acessa papi.api.br/agents
2. Clica "Criar agente" → escolhe "Pro" (R$ 49/mês)
3. Checkout Asaas — paga com cartão
4. ✅ Webhook Asaas PAYMENT_RECEIVED
5. Orquestrador: cria sub-key OmniRoute ($10/dia) + container Docker
6. Cliente recebe notificação: "Seu agente tá pronto!"
7. Acessa dashboard → vê instância "Pro" com status "Ativo"
8. Clica "Conectar WhatsApp" → vê QR code
9. Escaneia com celular → "Conectado!"
10. Amiga manda mensagem no WhatsApp da loja → Hermes responde com IA
11. Cliente acessa painel → vê histórico de conversas
12. No fim do mês: Asaas cobra R$ 49 → renewal automático
```

### 9.2 Fluxo inadimplência

```
1. Cliente para de pagar (cartão expirou)
2. Asaas detecta → PAYMENT_OVERDUE (3 dias após vencimento)
3. Orquestrador recebe webhook
4. docker stop hermes-{tenant}-{hash}
5. Status no Supabase = "suspended"
6. WhatsApp do cliente para de responder
7. Cliente acessa painel → banner "Instância pausada — pague pra continuar"
8. Cliente paga → Asaas PAYMENT_RECEIVED
9. docker start → Hermes volta com memória intacta
```

### 9.3 Fluxo budget estourado

```
1. Cliente usa IA intensamente num dia
2. OmniRoute detecta: dailyUsageLimitUsd = $10 atingido
3. OmniRoute bloqueia requisições (HTTP 429)
4. Hermes informa ao cliente: "Limite diário atingido"
5. Às 00:00 UTC: contador reseta (ou no dia seguinte)
6. Se cliente quer mais: upgrade pra Business
```

---

## 10. Métricas de sucesso

| Métrica | Meta (3 meses) | Meta (6 meses) |
|---|---|---|
| Instâncias ativas | 20 | 100 |
| MRR (Hermes) | R$ 2.000 | R$ 15.000 |
| Churn mensal | < 5% | < 3% |
| Tempo de setup | < 5 min | < 3 min |
| Uptime | 99.5% | 99.9% |
| NPS | > 40 | > 55 |

---

## 11. Roadmap de desenvolvimento

### Fase 0 — MVP (semanas 1-3)

**Objetivo:** validar que o sistema funciona end-to-end com 1 tenant

- [x] Orquestrador FastAPI (provisionamento, suspend/resume, delete)
- [x] Integração OmniRoute (criar sub-keys, budget)
- [x] Integração Asaas (webhook → criar/suspender)
- [ ] Supabase schema (criar tabelas + RLS)
- [ ] SDK TypeScript
- [ ] MCP server com 7 tools
- [ ] Deploy na VPS + Caddy
- [ ] Teste manual end-to-end (1 tenant beta)

**Entregável:** cliente beta consegue criar instância, conectar Telegram, e ver suspensão automática.

### Fase 1 — Soft launch (semanas 4-6)

**Objetivo:** abrir pra 20 clientes pagantes

- [ ] Dashboard /agents no Papi (React)
- [ ] Chat espelho (MVP — histórico do Telegram)
- [ ] WhatsApp via Papi API (QR no dashboard)
- [ ] Upgrade/downgrade de plano
- [ ] Email de boas-vindas + notificação de setup
- [ ] Painel de uso (tokens, custo)

**Entregável:** cliente paga, instância criada, conecta WhatsApp em < 5 min.

### Fase 2 — Crescimento (semanas 7-12)

**Objetivo:** 100 instâncias, revenue R$ 15k/mês

- [ ] Chat nativo no dashboard (streaming SSE)
- [ ] Discord + Slack
- [ ] Config de persona (SOUL.md no dashboard)
- [ ] Escolha de modelo
- [ ] Budget alerts por email/SMS
- [ ] Multi-usuário (vários admins por instância)
- [ ] K3s migration (> 30 tenants)
- [ ] Analytics avançado (conversas, retenção)

### Fase 3 — Escala (meses 4-6)

**Objetivo:** 500+ instâncias, multi-região

- [ ] Multi-região (VPS no Brasil + EUA)
- [ ] Migration de volume entre hosts
- [ ] API pública pra parceiros
- [ ] Marketplace de skills (pre-built)
- [ ] SSO / SAML (empresas)
- [ ] SLA 99.9% + status page

---

## 12. Riscos e mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| OmniRoute cai | Baixa | Alto | Hermes tem fallback pra OpenRouter direto |
| Container do tenant consume RAM excessiva | Média | Médio | cgroups + mem_limit por plano + monitoring |
| Asaas webhook não chega | Baixa | Médio | Retry logic + healthcheck do status da instância |
| WhatsApp ban (número pessoal) | Média | Alto | Avisar cliente pra usar número business; usar API oficial |
| Cliente não sabe usar o agente | Alta | Médio | Templates de persona + onboarding guiado |
| Custo de LLM maior que revenue | Média | Alto | Budget hard limit no OmniRoute; overage billing |
| Dados de cliente vazam entre tenants | Crítica | Crítico | Containers isolados + RLS + code review de security |

---

## 13. Dependências externas

| Dependência | Status | Notas |
|---|---|---|
| OmniRoute (`ai.ramelseg.com.br`) | ✅ Existente | Selbsthosted, acesso admin disponível |
| Hermes Agent (`nousresearch/hermes-agent:latest`) | ✅ Validado | Imagem docker hub, porta 8642, precisa `gateway run` |
| Supabase (papi.api.br) | ✅ Existente | URL + service role key necessárias |
| Asaas | ✅ Existente | Webhook configurado |
| Hermes Agent (`nousresearch/hermes-agent`) | ✅ Externo | Imagem Docker pública, MIT license |
| VPS | ✅ 2 disponíveis | Docker já instalado em uma |
| DNS | ⚠️ Pendente | Wildcard DNS *.papi.api.br → VPS |
| Caddy | ⚠️ Pendente | Instalar e configurar |
| Tailscale | ⚠️ Opcional | Recomendado pra devops |

---

## 14. Glossário

| Termo | Definição |
|---|---|
| **Hermes Agent** | Agente de IA open-source da Nous Research, com memória persistente e multi-canal |
| **Orquestrador** | Serviço que provisiona e gerencia instâncias Hermes por tenant |
| **OmniRoute** | Gateway LLM self-hosted que roteia requisições e controla budget/rate-limit |
| **Sub-key** | Chave de API do OmniRoute específica por tenant com budget isolado |
| **Container** | Instância Docker isolada rodando Hermes Agent |
| **Profile** | Recurso do Hermes que permite múltiplos agentes num mesmo runtime (não usado neste projeto — usamos containers) |
| **MCP** | Model Context Protocol — padrão para tools de IA; o Codex pluga via MCP |
| **Asaas** | Plataforma brasileira de cobrança por boleto/cartão |
| **BYOK** | Bring Your Own Key — cliente traz sua própria chave LLM |
| **Overage** | Cobrança adicional quando cliente excede o limite do plano |
