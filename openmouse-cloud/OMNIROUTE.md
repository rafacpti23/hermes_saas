# OmniRoute como provedor padrão de cada instância OpenMausBot

Data: 2026-12-10. Orquestrador em `orchestrator/` (Go, SQLite, API com master key).

## A ideia em uma frase

Toda instância OpenMausBot já nasce com modelo, sem o usuário configurar
nada: o orquestrador cria **1 sub-key no OmniRoute por tenant**, com budget
e rate limit do plano, e a injeta no container como provedor
OpenAI-compatible padrão.

## Como o OpenMausBot configura provedores (pesquisa)

Fontes: `docs.openmausbot.com` (Configuration, Providers), upstream
`milind-soni/OpenMausBot` (`docs/custom-engines.md`,
`apps/docs/content/docs/providers/model-providers.mdx`,
`server/instance-fleets.ts`, PR #1053) e o fork `rafacpti23/openmausbot`
(mesma base; nada no fork muda este mecanismo — o fork está sincronizado
com o upstream e a injeção é por variável de ambiente, fora do código do app).

O OpenMausBot tem um engine embutido **OpenAI-compatible** (na lista de
modelos aparece como "OpenAI-compatible (OpenRouter / Groq)"). Ele é
configurado de 3 jeitos, nesta ordem de prioridade (o ambiente vence o
arquivo, porque é aplicado depois que o `config.json` é lido):

| Jeito | Onde | Uso |
|---|---|---|
| Variáveis de ambiente | processo do servidor | **É o que o orquestrador usa** — funciona no Docker sem tocar em arquivo dentro do container |
| `config.json` | `~/.openmausbot/config.json` (no container: `/data/.openmausbot/config.json`) | top-level `"openaiCompat": {"key": …, "url": …}` preenche o engine embutido; `"instances"` com `driver: "openai-compat"` cria engines extras |
| Painel | Settings → Connections → Model providers | manual, por usuário — é o que queremos evitar |

As 3 variáveis de ambiente (documentadas no `model-providers.mdx` oficial
— "On a server you can set `OPENAI_COMPAT_API_KEY` and
`OPENAI_COMPAT_URL` instead" — e corroboradas por integrações
independentes, ex.: bf16.ai e o guia de Kubernetes do OpenMausBot):

| Variável | O quê |
|---|---|
| `OPENAI_COMPAT_URL` | base URL OpenAI-compatible — aqui, `<OMNIROUTE_BASE_URL>/v1` |
| `OPENAI_COMPAT_API_KEY` | chave — aqui, a sub-key do tenant |
| `OPENAI_COMPAT_MODEL` | modelo padrão do engine — aqui, `auto` (roteamento inteligente do OmniRoute) |

São lidas **no boot** do servidor: por isso vão como `-e` no `docker run`,
não depois. Nenhuma mudança no fork foi necessária.

Detalhe: o engine embutido é um só por workspace. Um tenant = um
container = um workspace, então 1 sub-key por tenant é exatamente o
isolamento certo. Se um dia um tenant precisar de 2 provedores ao mesmo
tempo, o caminho é a entrada extra em `"instances"` no `config.json`
(`driver: "openai-compat"`, `config: {url, model}`) — fora do escopo agora.

## Como o OmniRoute funciona (pesquisa)

Fontes: `omniroute.online`, docs do projeto (`diegosouzapw/OmniRoute`,
agora `cheaper-inference/OmniRoute`), skills da API (`omni-api-keys`,
`omni-budget`) e o cliente do Hermes SaaS (`hermes_saas/app/core/omniroute.py`,
que falava com este mesmo gateway).

- O OmniRoute é um gateway de IA: **1 endpoint OpenAI-compatible**
  (`<base>/v1`) na frente de centenas de provedores, com roteamento
  inteligente, fallback automático e compressão de tokens.
- Modelo `auto`: roteamento zero-config — o gateway escolhe o melhor
  provedor/modelo por chamada. É o modelo padrão que injetamos.
- O gateway do Rafa é **self-hosted em `https://ai.ramelseg.com.br`**
  (mesmo endereço que o Hermes SaaS usava). A nuvem pública do projeto é
  `https://cloud.omniroute.online` — não é a que usamos.
- Gerenciamento de chaves: `POST /api/keys` (Bearer com chave de scope
  `manage`), `GET /api/keys`, `PATCH /api/keys/{id}`, `DELETE /api/keys/{id}`,
  `GET /api/keys/{id}/reveal`, `GET /api/keys/{id}/usage-limits`. O segredo
  novo é devolvido **só na criação** — por isso o orquestrador o guarda no
  SQLite. Uso: `GET /api/usage/analytics?keyId=` (fallback
  `GET /api/usage/quota?keyId=`).

## Como a sub-key por tenant é gerada

O orquestrador não inventa a chave: ele pede ao gateway, com a manage key
(`OMNIROUTE_MANAGE_KEY`), no momento da criação da instância:

```
POST {OMNIROUTE_BASE_URL}/api/keys
Authorization: Bearer <OMNIROUTE_MANAGE_KEY>

{
  "name": "omc-<tenant>-<plano>",
  "rateLimits": [{"windowSec": 60, "max": <RPM do plano>}],
  "dailyUsageLimitUsd": <budget diário>,
  "weeklyUsageLimitUsd": <budget semanal>,
  "quotaWarnAt": 0.8,
  "quotaLimit": <budget diário * 1.5>,
  "quotaWindow": "day",
  "models": [<allowlist do plano>]   // [] = todos os modelos
}
```

Resposta: `{"id": "...", "key": "sk-or-..."}` (o Hermes aceitava `key` ou
`rawKey` — o nosso também). O `id` + o segredo vão para a tabela
`omniroute_keys` do SQLite (1 linha por instância). O segredo **nunca** é
devolvido pela API do orquestrador nem escrito em log.

O formato do corpo é o mesmo do cliente do Hermes SaaS
(`hermes_saas/app/core/omniroute.py`, função `create_subkey`), que operava
este mesmo gateway — é a melhor evidência disponível do schema sem acesso
ao gateway rodando. Revalidar na VPS contra a versão do gateway instalada
(ver "Falta validar").

### Limites por plano (iguais aos do Hermes SaaS, `app/core/plans.py`)

| Plano | RPM | Budget/dia | Budget/semana | Modelos liberados na sub-key |
|---|---|---|---|---|
| `free` | 10 | US$ 1 | US$ 5 | `anthropic/claude-haiku-4`, `openai/gpt-4o-mini` |
| `pro` | 60 | US$ 10 | US$ 50 | `anthropic/claude-sonnet-4`, `openai/gpt-4o`, `google/gemini-2.5-pro` |
| `business` | 300 | US$ 50 | US$ 300 | todos (`[]`) |

O modelo `hermes-papi` da allowlist do Hermes foi retirado: ele não existe
como modelo do OmniRoute para o OpenMausBot. O modelo injetado no container
é `OMNIROUTE_MODEL` (padrão `auto`) para todos os planos — a allowlist da
sub-key restringe o que o gateway aceita, não o que o container pede.

## Fluxo implementado

```
POST /v1/instances {tenant, plan}
  │ 1. valida tenant/plano, aloca porta
  │ 2. provisiona o provedor (antes do docker run):
  │      manage key configurada?
  │        SIM → POST /api/keys → sub-key do tenant (modo "managed")
  │        NÃO → há OMNIROUTE_SHARED_KEY?
  │                SIM → usa a chave compartilhada (modo "shared", dev)
  │                NÃO → sem provedor (modo "none", status "unconfigured")
  │      falha na sub-key → instância fica em "error" (502), nada é cobrado
  │ 3. docker run -d ... -e OPENAI_COMPAT_URL=<base>/v1
  │                      -e OPENAI_COMPAT_API_KEY=<sub-key>
  │                      -e OPENAI_COMPAT_MODEL=auto ...
  │    falha no container → revoga a sub-key criada (rollback, como o Hermes)
  │ 4. espera /api/health, gera o pareamento (openmausbot pair)
  │ 5. devolve instance + access com provider/provider_model/
  │    provider_status/provider_note
```

- `GET /v1/instances/{id}` e `GET /v1/instances` trazem `provider`,
  `provider_model`, `provider_status` (`configured` | `shared-key` |
  `unconfigured` | `error`) e `provider_note` (texto legível do que foi
  configurado). Compatibilidade: só campos novos; nada mudou de nome.
- `DELETE /v1/instances/{id}` remove container + volume **e revoga a
  sub-key** (`DELETE /api/keys/{id}`); se o gateway estiver fora do ar, a
  remoção não trava — o erro vai para o log do orquestrador.
- `GET /v1/instances/{id}/usage` lê o uso da sub-key no OmniRoute
  (`/api/usage/analytics`, fallback `/api/usage/quota`) e devolve o JSON cru
  do gateway, sem inventar campos. Sem sub-key gerenciada, mantém o
  comportamento antigo (`usage: null` + nota).
- `GET /health` traz o bloco `omniroute`: `enabled`, `base_url`, `model`,
  `manage_key_configured` (bool), `shared_key_configured` (bool) e
  `reachable` (bool ou `null` = não verificado — só verifica quando há
  credencial para testar: manage key via `GET /api/keys`, ou shared key via
  `GET /v1/models`). Nenhuma chave é exposta.

### Variáveis de ambiente (ver `orchestrator/.env.example`)

| Variável | Padrão | Para quê |
|---|---|---|
| `OMNIROUTE_ENABLED` | `1` | `0` desliga o provedor padrão |
| `OMNIROUTE_BASE_URL` | `https://ai.ramelseg.com.br` | raiz do gateway, sem `/v1` |
| `OMNIROUTE_MANAGE_KEY` | *(vazio)* | chave scope `manage` — cria 1 sub-key por tenant |
| `OMNIROUTE_SHARED_KEY` | *(vazio)* | fallback dev: 1 chave para todos os tenants |
| `OMNIROUTE_MODEL` | `auto` | modelo injetado no OpenMausBot |

### Arquivos alterados

- `orchestrator/main.go` — config OmniRoute; planos (`planPolicies`,
  mesmos limites do Hermes); cliente OmniRoute (`createSubKey`,
  `deleteKey`, `ping`, `usage`); `provisionProvider` + `providerEnvArgs`
  (as 3 vars `OPENAI_COMPAT_*` no `docker run`); rollback da sub-key se o
  container falhar; revogação no delete; `/usage` via OmniRoute; bloco
  `omniroute` no `/health`; campos `provider*` na instância e no `access`;
  tabela `omniroute_keys` + colunas `provider*` no SQLite (com migração
  para bancos já existentes).
- `orchestrator/omniroute_test.go` — testes unitários (novo).
- `orchestrator/.env.example` — seção OmniRoute (valores demo).
- `orchestrator/README.md` — seção OmniRoute + endpoints + fluxo.
- `test/fake-omniroute.py` — fake do gateway (novo, só para teste).
- `test/fake-docker` — grava os args do `docker run` por container, para o
  teste conferir a injeção das variáveis.

Não foi mexido: `panel.html`, funcionalidade existente, `go.mod`/`go.sum`
(sem dependências novas — só stdlib).

### Segurança

- A manage key e as sub-keys nunca aparecem em log, resposta de API ou
  `/health` (só booleanos "configurada?").
- A sub-key fica no SQLite (`omniroute_keys`) porque o gateway só a devolve
  na criação. Proteja o arquivo do banco: permissão 0600, fora do repo,
  backup com o mesmo cuidado que uma senha.
- A sub-key é revogada na remoção da instância e no rollback de falha.
- Se o gateway cair, criar instância falha com 502 explícito (em vez de
  criar um bot sem modelo e cobrar depois). Pausar/retomar/listar não
  dependem do gateway.

## O que foi testado localmente (2026-12-10)

Ambiente: VM sem Docker real (containers não sobem aqui — ver `TESTE.md`
§ 3). Testes com Docker simulado (`test/fake-docker` + `test/fake-harness.py`)
e gateway simulado (`test/fake-omniroute.py`).

- `go build` limpo, `go vet` limpo, `gofmt` limpo.
- `go test ./...` — **PASSOU** (7 testes): limites dos 3 planos; corpo do
  `POST /api/keys` igual ao do Hermes; cliente OmniRoute contra gateway
  falso (`ping`, criar, uso, revogar, erro 401, campo `rawKey`); as 3
  variáveis `OPENAI_COMPAT_*` montadas corretamente (inclusive com barra
  no fim da base URL); nada injetado sem chave.
- End-to-end com `fake-docker` + `fake-omniroute` (orquestrador na porta
  8000, `OMNIROUTE_BASE_URL=http://127.0.0.1:12028`,
  `OMNIROUTE_MANAGE_KEY=demo-manage-key`, `MASTER_KEY=demo-master-key`):
  - `GET /health` → `omniroute: {enabled: true, base_url: ...,
    model: "auto", manage_key_configured: true, reachable: true}`.
  - `POST /v1/instances {tenant: teste-omni, plan: pro}` → **201**,
    `provider_status: "configured"`, `provider_model: "auto"`, instância
    `running` com pairing URL do fake.
  - O log do fake-gateway registrou `POST /api/keys` com
    `name: "omc-teste-omni-pro"`, `rateLimits: [{windowSec: 60, max: 60}]`,
    `dailyUsageLimitUsd: 10`, `weeklyUsageLimitUsd: 50`,
    `quotaLimit: 15`, `models: [claude-sonnet-4, gpt-4o, gemini-2.5-pro]`.
  - Os args do `docker run` gravados pelo fake-docker contêm
    `OPENAI_COMPAT_URL=http://127.0.0.1:12028/v1`,
    `OPENAI_COMPAT_API_KEY=sk-or-fake-omc-teste-omni-pro`,
    `OPENAI_COMPAT_MODEL=auto`.
  - `GET /v1/instances/{id}/usage` → devolveu o uso do fake-gateway
    (`provider: "omniroute"`, `tokens_in: 0, ...`).
  - `DELETE /v1/instances/{id}` → o log do fake-gateway registrou
    `DELETE /api/keys/or-key-1` (sub-key revogada).
  - Modo sem manage key e sem shared key → instância criada com
    `provider_status: "unconfigured"` e nota explicando; sem `-e`
    `OPENAI_COMPAT_*` no `docker run`.
  - Modo shared key → `provider_status: "shared-key"`, sem chamada ao
    `/api/keys`.
  - Manage key errada → criação falha com **502** e a instância fica em
    `error` com `provider_status: "error"`.
  - `GET /` continua servindo o painel; `GET /v1/instances` lista com os
    campos novos. Nenhuma regressão no fluxo antigo (o ciclo
    criar/pausar/retomar/remover do `TESTE.md` § 4 continua válido).

Isto prova a **lógica do orquestrador** (sub-key, injeção, rollback,
revogação). Não prova o OpenMausBot de verdade nem o gateway de verdade.

## O que falta validar na VPS (com Docker + gateway reais)

1. **O bot responde usando o OmniRoute.** Subir 1 instância real e mandar
   uma mensagem no app pareado: o bot tem que responder sem nenhuma
   configuração manual. Se responder, a injeção funciona de ponta a ponta.
2. **As 3 variáveis são lidas no boot na imagem `stable`.** Confirmar nos
   logs do container que o engine OpenAI-compatible aponta para o
   OmniRoute (e que `OPENAI_COMPAT_MODEL=auto` é aceito — a variável é
   documentada por terceiros; o `model-providers.mdx` oficial documenta
   `OPENAI_COMPAT_URL` e `OPENAI_COMPAT_API_KEY` explicitamente).
3. **O schema do `POST /api/keys` no gateway instalado.** O corpo usado é
   o do cliente do Hermes SaaS, contra este mesmo gateway — mas a versão
   do OmniRoute pode ter mudado. Se o gateway devolver 400/422, conferir
   o schema em `GET /api/openapi/spec` do gateway e ajustar
   `buildSubKeyBody`. (Tentativa de ler o spec de `ai.ramelseg.com.br`
   nesta VM falhou — host não resolvível daqui; não é evidência de que o
   gateway esteja fora do ar.)
4. **Modelo `auto` + allowlist restrita.** O plano `free`/`pro` restringe
   os modelos da sub-key; validar que o modelo virtual `auto` não é
   bloqueado por essa allowlist. Se for, ajustar: ou `models: []` para
   todos os planos, ou `OMNIROUTE_MODEL` com um modelo concreto da
   allowlist (ex.: `anthropic/claude-sonnet-4`).
5. **Budget e rate limit na prática.** Estourar o budget do plano `free`
   (US$ 1/dia) e ver se o gateway bloqueia e o que o bot responde.
6. **Uso real no `/usage`.** Conferir os campos que o gateway devolve em
   `/api/usage/analytics` e, se fizer sentido, mapear os principais
   (`tokens_in/out`, `cost_usd`) em vez de devolver o JSON cru.
7. **Revogação órfã.** Se o orquestrador cair entre criar a sub-key e
   subir o container, a sub-key fica órfã no gateway (sem instância).
   Hoje não há reconciliação — documentar como item futuro (varredura
   periódica ou checagem no boot).
