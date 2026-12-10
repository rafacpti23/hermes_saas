# Relatório da noite — OpenMausBot Cloud (2026-12-10 → 2026-12-11)

Rafa dormiu e pediu tudo pronto ao acordar, sem perguntas. Este relatório
resume o que foi feito durante a noite, o que foi testado e o que ficou
pendente. Tudo em português, direto ao ponto.

## Resumo executivo

- **Dashboard refeito** (prioridade alta): painel novo, profissional, com
  métricas, busca/filtro, cards com código + URL + QR de pareamento, modais
  de confirmação e troca de senha, toasts de erro, e uma aba **"API &
  Documentação"** com todos os endpoints + exemplos de curl.
- **OmniRoute como provedor padrão**: implementado no orquestrador — ao
  criar uma instância, ele cria 1 sub-key OmniRoute por tenant e injeta
  `OPENAI_COMPAT_URL` / `OPENAI_COMPAT_API_KEY` / `OPENAI_COMPAT_MODEL=auto`
  no container. O bot já nasce com modelo, sem o usuário configurar nada.
- **Documentação auditada**: 19 achados corrigidos nos docs; nome do
  produto unificado para OpenMausBot/MausBot.
- **Código aliviado**: binário do orquestrador de ~14 MB para ~8,4 MB,
  sem cortar nada; `go vet` e testes limpos.
- **OpenMausBot mais rápido e inteligente**: análise validada no código
  atual (fork agora 3 commits atrás do upstream), com plano strangler-fig
  para o Gateway em Go e checklist para transformar cada instância numa
  ferramenta de desenvolvimento (engines de código, sandbox, skills).
- **WhatsApp e Telegram**: conclusão honesta — o OpenMausBot **não tem**
  canal nativo de nenhum dos dois; o desenho de como construir a ponte
  está pronto (Telegram primeiro, WhatsApp depois via Papi API).
- **GitHub atualizado**: tudo foi subido para `rafacpti23/hermes_saas`,
  pasta `openmouse-cloud/`, na `main` (ver "Entrega no GitHub" abaixo).

## O que foi feito em cada frente

### 1. Auditoria da documentação — [AUDITORIA.md](sandbox://workspace/openmouse-cloud/AUDITORIA.md)
19 achados corrigidos em PLANO.md, TESTE.md, leveza-openmausbot.md,
openmausbot-notas.md e orchestrator/README.md. Exemplos: "Open Mouse"
→ "OpenMausBot Cloud" em todos os docs; corrigido que o orquestrador usa
a imagem oficial do upstream (o fork não publica imagem); LLM por tenant
estava descrito como feito, mas não estava implementado (agora está —
ver frente 2); validade do código de pareamento confirmada: 10 min, uso
único; flags do `docker run` completadas; QR do painel depende do serviço
externo `api.qrserver.com` (documentado).

### 2. OmniRoute como provedor padrão — [OMNIROUTE.md](sandbox://workspace/openmouse-cloud/OMNIROUTE.md)
Pesquisa: o engine OpenAI-compatible do OpenMausBot é configurado por
`OPENAI_COMPAT_URL` / `OPENAI_COMPAT_API_KEY` / `OPENAI_COMPAT_MODEL`
(docs oficiais), e o OmniRoute é um gateway OpenAI-compatible com modelo
`auto`. O formato da sub-key veio do cliente do próprio Hermes SaaS.
Implementado em `orchestrator/main.go` (+ `omniroute_test.go`, 7 testes):
cria sub-key por tenant (free 10 RPM/US$1 dia, pro 60/US$10, business
300/US$50), injeta as 3 variáveis no `docker run`, guarda a chave no
SQLite (tabela `omniroute_keys`), rollback revogando a chave se o
container falhar, `DELETE` revoga a chave, modos fallback (chave
compartilhada dev / sem provedor) e kill switch `OMNIROUTE_ENABLED=0`.
`GET /v1/instances/{id}/usage` agora lê o uso real no OmniRoute;
`GET /health` traz bloco `omniroute`. Variáveis documentadas em
`.env.example` e no README.

### 3. Dashboard refeito — [orchestrator/panel.html](sandbox://workspace/openmouse-cloud/orchestrator/panel.html)
Reescrito do zero (57 KB): topo fixo com logo oficial, pílula de saúde
da API, abas Instâncias | API & Documentação, métricas (total/rodando/
pausadas/criando/com erro), criar com validação de tenant, busca/filtro,
cards em grade, card de pareamento com código grande + URL + QR (com
fallback se o serviço de QR falhar) + "Copiar dados de acesso", modal de
confirmação na remoção, modal de troca de senha, toasts, valores com
escape contra XSS, responsivo. Compatível com a API atual — nenhum
endpoint novo foi chamado. Skill de frontend/dashboard: a busca não
retornou nenhuma aplicável; seguiu-se o padrão profissional de admin
dashboard em tema escuro.

### 4. Documentação dos endpoints no dashboard — [openapi.json](sandbox://workspace/openmouse-cloud/openapi.json)
Aba "API & Documentação" dentro do painel com os 12 endpoints reais
(criar/listar/detalhar/pausar/retomar/remover/uso/health, login/logout/
troca de senha/me), método, auth, curl com botão de copiar, respostas e
erros reais (400/401/404/502/503 e 200 com warning), mais "o que a Papi
vai consumir" e o modelo da instância. `openapi.json` (OpenAPI 3.0.3)
fiel aos endpoints de `main.go`, incluindo os campos novos do OmniRoute
(`provider`, `provider_model`, `provider_status`, `provider_note`) e o
bloco `omniroute` do `/health`. Proposta de servir o spec no próprio
orquestrador (`GET /openapi.json`) registrada em
[ENDPOINTS-PROPOSAL.md](sandbox://workspace/openmouse-cloud/ENDPOINTS-PROPOSAL.md)
(não implementada nesta noite).

### 5. Alívio do código — [ALIVIO.md](sandbox://workspace/openmouse-cloud/ALIVIO.md)
Binário 14 MB → 8,4 MB com `make build` (`-trimpath -ldflags="-s -w"`,
novo `orchestrator/Makefile`); protótipo Gateway 8,9 MB → 6,3 MB com as
mesmas flags. Fusão da duplicação pause/resume num helper. Branding
"Open Mouse" restante em `main.go` corrigido. Dependências: só 2
(sqlite3 e bcrypt), nada pesado para cortar. `go vet` limpo, `gofmt`
limpo, testes passando.

### 6. OpenMausBot mais rápido e inteligente — [OPENMAUSBOT-MELHORIAS.md](sandbox://workspace/openmouse-cloud/OPENMAUSBOT-MELHORIAS.md)
Fork agora 3 commits atrás do upstream (0.1.201); novidade relevante:
página de skills por workspace. Upstream já extrai handlers de
`server/index.ts` (1,17 MB) para `server/routes/` — valida o
strangler-fig. 6 oportunidades novas de velocidade e 5 gaps no protótipo
Go (o mais grave: mint de pareamento sem autenticação — a Fase 2 deve
delegar o pareamento ao Node). Lado inteligente: 17+ engines incluindo
engine Hermes ACP nativo, sandbox `bot-box` (on por padrão em servidores
novos desde 0.1.193), skills (teto 100/32 KB por turno), rotinas,
webhooks, MCP nos dois sentidos, Bot API. Checklist D1–D15 por instância
e receita de time de dev (Chief + Arquiteto + Dev + Revisor + QA).

### 7. Canais WhatsApp e Telegram — [CANAIS.md](sandbox://workspace/openmouse-cloud/CANAIS.md)
**Não existe canal nativo de WhatsApp nem de Telegram no OpenMausBot**
(verificado na árvore completa do upstream: zero arquivos com esses
nomes; docs sem resultados). "Channels" no app são salas internas, não
conectores. Telegram/iMessage estão como "coming soon" no plano pago do
Cloud do autor; WhatsApp nem aparece no roadmap. Slack existe só no
Cloud do autor (componente Admin fechado, não reutilizável). Desenho
pronto: relay/ponte no orquestrador (webhook do canal → API do harness
→ resposta), tabela de credenciais por tenant, endpoints sugeridos
(`/v1/instances/{id}/channels`, QR, webhooks, status). Recomendação:
Telegram primeiro (token BotFather), WhatsApp depois via Papi API.

## O que foi testado e como

- `go build` limpo (com `GOROOT=$HOME/go-toolchain/go` — o Go desta VM
  vive em `~/go-toolchain/go`, não em `/usr/local/go`; o README já foi
  corrigido sobre isso na auditoria), `go vet` limpo, `gofmt` limpo,
  `go test ./...` no orquestrador (7 testes OmniRoute, ok) e no protótipo
  Gateway (8/8, ok).
- Orquestrador servido na porta 8000 com o painel novo: `GET /health`
  → 200 com bloco `omniroute`; `GET /` → 200, 57.425 bytes, aba "API &
  Documentação" presente; login demo → `{"user":"admin"}`.
- E2E com Docker e OmniRoute simulados (`test/fake-docker`,
  `test/fake-omniroute.py`): criação 201 com `provider_status:
  "configured"`, as 3 variáveis presentes nos args do `docker run`,
  `/usage` lendo o gateway, `DELETE` revogando a sub-key, modos
  `unconfigured`/chave compartilhada/manage key errada (502).
- `POST /v1/instances` sem Docker → erro honesto ("Docker não está
  disponível nesta máquina"), sem fingir que criou instância.
- `openapi.json` validado como JSON; painel validado com `node --check`.

## O que NÃO foi possível validar (e por quê)

- **Container real do OpenMausBot**: Docker não sobe containers nesta
  VM (init falha com `operation not permitted`). Só na VPS.
- **VPS de teste (74.1.20.131)**: SSH de saída está desligado para o
  agente — não foi possível entrar na VPS. Rafa precisa ligar o SSH nas
  configurações do Muse, ou rodar o script de um comando
  (`vps-teste.sh`, não subido ao GitHub) no terminal da VPS.
- **OmniRoute ao vivo**: o gateway `ai.ramelseg.com.br` não resolveu
  desta VM; o schema do `POST /api/keys`, o modelo `auto` na allowlist e
  o uso real só podem ser confirmados com o gateway e o container reais.
  Tudo isso está listado como checklist em OMNIROUTE.md.
- **QR code no navegador**: o serviço `api.qrserver.com` não respondeu
  aos testes de rede desta VM; o painel tem fallback que esconde o QR se
  a imagem falhar — vale confirmar no navegador do Rafa.
- **Autenticação da API do harness para o relay de canais**: primeiro
  item a verificar num container real antes de construir a ponte
  WhatsApp/Telegram.

## Próximos passos para o Rafa

1. **Validar na VPS**: ligar o SSH no Muse (ou rodar `vps-teste.sh` lá)
   e criar 1 instância real — conferir pareamento, QR, bot respondendo
   via OmniRoute e o painel novo no navegador.
2. **Confirmar o QR** no navegador (ver item acima).
3. **Decidir o nome do repositório**: o código está em
   `rafacpti23/hermes_saas`, pasta `openmouse-cloud/` — renomear quando
   quiser.
4. **Canais**: aprovar Telegram primeiro (relay no orquestrador) antes
   de construir; WhatsApp depois, via Papi API.
5. **Sincronizar o fork** `rafacpti23/openmausbot` com o upstream (3
   commits atrás) antes de construir em cima dele.
6. **Trocar as senhas demo** (admin/admin123, demo-master-key) antes de
   qualquer uso real.

## Entrega no GitHub

Repositório `rafacpti23/hermes_saas`, pasta `openmouse-cloud/`, branch
`main` — novo commit com todo o trabalho da noite (dashboard novo,
OmniRoute, auditoria, relatórios, openapi.json, ALIVIO.md e este
relatório). Arquivos do Hermes intocados. NÃO foram subidos:
`vps-teste.sh` (tem o IP da VPS), o tarball, nem o binário compilado.
Senha da VPS não foi salva em lugar nenhum.

## Arquivos (todos em ~/workspace/openmouse-cloud/)

- [RELATORIO-NOITE.md](sandbox://workspace/openmouse-cloud/RELATORIO-NOITE.md) — este relatório
- [AUDITORIA.md](sandbox://workspace/openmouse-cloud/AUDITORIA.md) — auditoria da documentação
- [OMNIROUTE.md](sandbox://workspace/openmouse-cloud/OMNIROUTE.md) — OmniRoute como provedor padrão
- [OPENMAUSBOT-MELHORIAS.md](sandbox://workspace/openmouse-cloud/OPENMAUSBOT-MELHORIAS.md) — mais rápido e inteligente
- [CANAIS.md](sandbox://workspace/openmouse-cloud/CANAIS.md) — WhatsApp e Telegram
- [ALIVIO.md](sandbox://workspace/openmouse-cloud/ALIVIO.md) — alívio do código
- [openapi.json](sandbox://workspace/openmouse-cloud/openapi.json) — OpenAPI 3 dos endpoints
- [ENDPOINTS-PROPOSAL.md](sandbox://workspace/openmouse-cloud/ENDPOINTS-PROPOSAL.md) — proposta GET /openapi.json
- [orchestrator/main.go](sandbox://workspace/openmouse-cloud/orchestrator/main.go) — orquestrador (OmniRoute + alívio)
- [orchestrator/panel.html](sandbox://workspace/openmouse-cloud/orchestrator/panel.html) — painel refeito
- [orchestrator/Makefile](sandbox://workspace/openmouse-cloud/orchestrator/Makefile) — build enxuto
- [orchestrator/omniroute_test.go](sandbox://workspace/openmouse-cloud/orchestrator/omniroute_test.go) — 7 testes OmniRoute
- [test/fake-omniroute.py](sandbox://workspace/openmouse-cloud/test/fake-omniroute.py) — fake do gateway p/ testes
