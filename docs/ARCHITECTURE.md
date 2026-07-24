# Arquitetura

## Visão geral

O **Papi Hermes Orchestrator** é o componente de backend que traduz intenções do seu SaaS (Papi) em containers Docker do Hermes Agent rodando, com isolamento, billing e segurança.

## Componentes

### 1. Papi SaaS (frontend)

- **Stack**: React + Vite + Supabase
- **Auth**: Supabase Auth
- **Billing**: Asaas (webhooks)
- **Módulo novo**: `/agents` (lista, cria, gerencia instâncias Hermes)
- **BFF**: Supabase Edge Function que proxia chamadas pro orquestrador

### 2. Orquestrador (FastAPI)

- **Localização**: VPS do Papi
- **Responsabilidade**: traduzir requests em ações Docker + chamadas OmniRoute + logs Supabase
- **APIs expostas**:
  - REST: `/v1/instances`, `/v1/instances/{id}/...`, `/v1/webhooks/...`
  - MCP: 7 tools pra Codex invocar

### 3. OmniRoute (sua infraestrutura existente)

- **Localização**: `https://ai.ramelseg.com.br` (self-hosted)
- **Função**: proxy LLM com rate limit + budget por sub-key
- **Integração**: orquestrador cria 1 sub-key por tenant com `dailyUsageLimitUsd` etc

### 4. Containers Hermes (1 por tenant)

- **Imagem**: `nousresearch/hermes-agent:stable`
- **Porta interna**: 8642 (API server OpenAI-compat)
- **Porta externa**: 8642 + N (mapeada)
- **Volumes**: `hermes-data-{tenant_id}` em `/opt/data` (memória, skills, sessions)
- **Sandbox**: read-only root, caps dropadas, no-new-privileges, `tmpfs` em /tmp
- **Limites**: memória + CPU variam por plano

### 5. Supabase (banco do Papi)

- **Tabelas novas** (definidas em `docs/supabase_schema.sql`):
  - `hermes_instances` — estado das instâncias
  - `hermes_channels` — canais conectados
  - `hermes_audit_log` — log de eventos (instance.created, channel.connected, instance.suspended_via_asaas, etc)
- **RLS**: tenant só vê as próprias linhas

## Fluxos

### Fluxo 1: Cliente compra um Hermes pela primeira vez

```
1. Cliente no Papi: clica "Criar agente" → escolhe plano → checkout Asaas
2. Asaas processa pagamento
3. Asaas envia webhook → POST /v1/webhooks/asaas
4. Orquestrador:
   a. Cria sub-key no OmniRoute (dailyLimitUsd = $X)
   b. Sobe container Docker (imagem hermes, envs injetadas, volume criado)
   c. Espera /health do container (timeout 60s)
   d. Salva em hermes_instances
   e. Loga em hermes_audit_log
5. Cliente recebe email "Sua instância tá pronta"
6. Cliente acessa /agents no Papi, vê a instância
7. Cliente clica "Conectar Telegram" → insere token → orquestrador valida via getMe → grava no .env do container → restart
```

### Fluxo 2: Cliente deixa de pagar

```
1. Asaas detecta inadimplência
2. Asaas envia PAYMENT_OVERDUE → POST /v1/webhooks/asaas
3. Orquestrador:
   a. docker.stop(container)
   b. status = "suspended" no Supabase
   c. Loga
4. Container para → bot do Telegram/WhatsApp para de responder
5. Cliente acessa painel → vê "instância suspensa — pague pra reativar"
```

### Fluxo 3: Cliente paga de novo

```
1. Asaas envia PAYMENT_RECEIVED
2. Orquestrador:
   a. docker.start(container)
   b. _wait_healthy (timeout 60s)
   c. status = "active"
   d. Loga
3. Container volta — bot responde, memória/skills intactas (volume preservado)
```

### Fluxo 4: Cliente estourou budget do LLM

```
1. OmniRoute detecta que dailyUsageLimitUsd foi atingido
2. OmniRoute envia webhook → POST /v1/webhooks/omniroute com event=quota.exceeded
3. Orquestrador:
   a. Identifica instância pela key_id
   b. docker.stop(container)
   c. Loga como suspended_budget_exceeded
4. Bot para de responder
5. Cliente vê no painel "limite de uso atingido — faça upgrade"
```

### Fluxo 5: Upgrade de plano (free → pro)

```
1. Cliente no Papi: clica "Upgrade pra Pro" → Asaas cobra
2. Asaas envia PAYMENT_RECEIVED com novo valor
3. Orquestrador:
   a. Identifica instância existente do tenant
   b. PATCH /api/keys/{id} no OmniRoute com novos limites
   c. (Opcional) docker.restart com mais memória/CPU
4. Cliente volta a ter acesso com limites maiores
```

## Decisões de design

### Por que 1 container por tenant (e não profiles)?

Hermes Agent suporta **profiles** (múltiplos no mesmo runtime), mas:

- Profiles não isolam processos (mesmo Python process)
- Se um tenant crashar o runtime, derruba todos
- Filesystem é compartilhado — risco de leak entre tenants
- Containerização dá isolamento de verdade (namespaces, cgroups, rede)

Custo extra: ~50MB RAM por container idle. Aceitável.

### Por que Docker SDK e não Docker Compose?

- Orquestrador precisa **criar/destruir containers dinamicamente** baseado em eventos
- Docker SDK permite isso programaticamente
- Compose é estático (arquivo YAML) — não serve pra multi-tenant dinâmico

### Por que FastAPI e não Flask/Django?

- Async nativo (httpx async, docker SDK tem API sync mas funciona em threadpool)
- Validação automática com Pydantic
- OpenAPI/Swagger automático (`/docs`)
- FastMCP integra direto

### Por que MCP server HTTP+SSE (e não stdio)?

- stdio só funciona local
- HTTP+SSE permite Codex plugar **de qualquer lugar** (celular, browser, outra máquina)
- Autenticação via Bearer token (mesmo padrão da REST)

## Limitações conhecidas (MVP)

- **Não tem auto-restart proativo**: se um container crashar, só é detectado no próximo healthcheck
- **Sem rate limit global no orquestrador**: confiamos no rate limit do OmniRoute por sub-key
- **WhatsApp depende da Papi API**: se a Papi API cair, WhatsApp cai junto
- **Migration entre VPS é manual**: precisa mover volume Docker
- **Sem UI**: dashboard é responsabilidade do Papi (que tem React)

## Roadmap

| Fase | Quando | O que |
|---|---|---|
| 0 (MVP) | agora | Orquestrador + SDK + MCP + Supabase schema + docs |
| 1 | 1-2 meses | Reverse proxy com Caddy + healthcheck proativo + logs centralizados |
| 2 | 2-4 meses | K3s quando passar de 30 tenants + métricas Prometheus |
| 3 | 4-6 meses | Suporte a mais canais (Teams, Signal) + multi-região |
