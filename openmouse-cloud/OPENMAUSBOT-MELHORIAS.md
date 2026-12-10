# OpenMausBot mais rápido e mais inteligente — análise + plano

Data: 2026-12-10. Autor: subagente de pesquisa/engenharia (Mel).
Documento-irmão: `leveza-openmausbot.md` (análise de leveza + plano Go) e
`openmausbot-notas.md` (exploração geral do fork). Este documento **avança**
sobre os dois — não os repete: valida o que foi afirmado neles com fontes
novas de hoje, registra o que mudou no upstream desde então, aponta as
lacunas encontradas no protótipo Go e documenta o lado "inteligente" (o
OpenMausBot como ferramenta de desenvolvimento, não só bot de chat).

## 0. Método e status de validação — ler antes de acreditar em qualquer número

| Item | Status |
|---|---|
| Leitura de código/docs do fork `rafacpti23/openmausbot` e do upstream `milind-soni/OpenMausBot` | Feito nesta sessão, via web + API do GitHub |
| Leitura de `docs.openmausbot.com` (engines, computers, skills, automation, bot-api) | Feito nesta sessão |
| Revisão do protótipo `gateway-go-prototipo/` (`gateway.go`, `README.md`) | Feito nesta sessão, só leitura |
| Teste com container Docker real | **NÃO feito** — Docker não roda nesta VM |
| Teste na VPS (74.1.20.131) | **NÃO feito** — SSH de saída está desligado |
| Re-execução dos testes do protótipo Go (`go test ./...`) | **NÃO feito nesta sessão** — o Go instalado em `/tmp` na sessão anterior era efêmero e não existe mais (`which go` vazio, nenhum binário em `/usr/local/go`, `/opt/go` ou `~/go`). Os números do protótipo citados aqui (8/8 testes, binário ~8,9 MB, RSS ~7 MB) são os **medidos em 2026-12-10** e registrados no `README.md` do protótipo — não foram re-medidos hoje |
| Números de RAM/processos do upstream (~1 GB parado, ~700 MB por bot, etc.) | **Documentados pelo próprio projeto** em `docs/self-hosting.md`, não medidos por mim |

Regra seguida em tudo: **nada de cortar funcionalidade — só otimização**,
e nenhum ganho é afirmado sem dizer se é medido, documentado ou estimado.

## 1. O que mudou desde `leveza-openmausbot.md` (manhã de 2026-12-10)

### 1.1 O fork está agora 3 commits atrás do upstream (era 2)

Verificado hoje via API do GitHub (2026-12-10 ~05:45 UTC):

| Repo | HEAD | Data |
|---|---|---|
| Fork `rafacpti23/openmausbot` | `3d05444ccdc2` ("Composio: bots can no longer remove an app's connection (#9286)") | 2026-12-09 17:04 UTC |
| Upstream `milind-soni/OpenMausBot` | `ad8f542fead4` ("Skills page: say library, not workspace (#9315)") | 2026-12-10 05:05 UTC |

Os 3 commits que o fork não tem:

1. `6edbee7519b5` — **"Skills: a Finder-style page for every bot's skills (#9297)"** (2026-12-10 03:07 UTC). Página única para ver e organizar skills de todo o workspace (todos os bots, departamentos, bots individuais, dispositivos). Arrastar/soltar, importar pastas, `.skill`/`.zip`, `SKILL.md` ou scripts (`.mjs`, `.py`, `.sh`), importar de GitHub, skills.sh ou `npx skills add`. Skills já presentes no computador (Claude Code, Codex, Hermes, OpenClaw, Agents, Cursor) aparecem como locais só-leitura que podem ser copiados. **Relevante para o lado "inteligente" (§ 5)** — e um motivo a mais para sincronizar o fork antes de construir em cima dele.
2. `cc4c43608dd5` — "chore(release): bump version to 0.1.201 (#9311)" (2026-12-10 03:16 UTC). Versão atual do upstream: **0.1.201** (o fork está em 0.1.200).
3. `ad8f542fead4` — "Skills page: say library, not workspace (#9315)" (2026-12-10 05:05 UTC). Correção de texto: a palavra "workspace" é recusada pelo "English word guard" do projeto e quebrou o preflight da release 0.1.201.

**Ação recomendada antes de qualquer trabalho em cima do fork:** `git fetch upstream && git merge upstream/main` (o fork não tem commits próprios, então o merge é limpo — verificado em `openmausbot-notas.md` § 4). O projeto anda vários commits por dia; construir sobre um fork desatualizado é construir sobre comportamento que já mudou.

### 1.2 `server/index.ts` continua crescendo — e o upstream já luta contra isso

Verificado hoje via API do GitHub: `server/index.ts` no `main` do upstream tem
agora **1.175.901 bytes** (era 1.175.263 bytes na leitura da manhã — +638 bytes
em um dia). As referências de linha do `leveza-openmausbot.md`
(`L26531` health, `L26677` pairing, `L30470` SSE) continuam válidas como
aproximação, mas **podem ter deslocado algumas linhas** — conferir antes de
citar linha exata em código novo.

Evidência de que o monolito é dor conhecida do próprio upstream: o commit
`15d2d6af85dc9` ("feat(auth): sign-in for MausBot, the Chrome extension
(#9163)", já presente no fork) diz literalmente: *"Keeps server/index.ts
under its size cap after main's latest changes: the pairing-code handler (and
the admin's fresh code…) now lives in `server/routes/pairing-code.ts`,
unchanged."* Ou seja: **o upstream já pratica a mesma estratégia
strangler-fig dentro do Node** — extrair handlers do `index.ts` para módulos
de rota, sem mudar comportamento. Isso valida os itens 6 e 7 do
`leveza-openmausbot.md` § 4 (lazy-load de rotas e quebra do `index.ts`) e
sugere um caminho extra: **acompanhar as extrações do upstream em vez de
fazer as nossas** — cada release já entrega parte desse trabalho de graça.

### 1.3 Validações desta sessão (o que foi re-checado e confirmado)

| Afirmação do `leveza-openmausbot.md` | Re-checagem hoje | Resultado |
|---|---|---|
| `server/index.ts` ~1,17 MB / 31.604 linhas | API GitHub: `size: 1175901` no `main` | Confirmado (cresceu 638 bytes) |
| ~150 módulos em `server/routes/` | Não re-contado hoje; o commit `15d2d6a` confirma extrações contínuas para `server/routes/` | Mantido; contagem exata precisa de nova listagem |
| Drivers Claude/Codex/Grok via CLI | `server/drivers/` listado via API: existe subpasta `acp/` e dezenas de `agents-*.ts` (`agents-call.ts`, `agents-bridge.ts`, `agents-call-triggers.ts`, `agents-burst-tool.ts`…) | Confirmado; a camada de drivers é maior e mais ramificada do que o resumo anterior sugeria — há uma "bridge" de agentes com triggers, burst e call-cards |
| Health exato `{"app":"openmausbot"}` | Confirmado no `README.md` do protótipo e nos docs; healthcheck do Docker usa `grep -q openmausbot` | Confirmado |
| Bot API: 10 chamadas/min por chave, 50 em atendimento, corpo ≤ 256 KB, `wait` até 300 s | Lido na íntegra em `docs/bot-api.md` (upstream `main`, hoje) | Confirmado, com detalhes novos — ver § 5.6 |
| Webhook receiver só `/health` e `/hooks/...` na porta 8800 | Confirmado em `docs/bot-api.md` e na doc de automação | Confirmado |
| Relay com versão Rust | Não re-verificado hoje; mantido do documento anterior | Mantido |
| Números de RAM/processos | Não re-medidos (sem container); continuam sendo os documentados pelo projeto | Mantido como DOCUMENTADO |

---

# PARTE A — MAIS RÁPIDO

## 2. Onde o ganho de velocidade está (revisão priorizada)

A análise de leveza (§ 4 do documento anterior) continua válida na íntegra.
Esta seção **não a repete**: registra só o que esta sessão acrescentou —
novas oportunidades encontradas lendo os docs de hoje, e as lacunas do
protótipo Go que precisam ser fechadas antes de qualquer uso real.

### 2.1 Novas oportunidades de velocidade encontradas nesta sessão

| # | Oportunidade | Evidência | Ganho esperado | Risco | Status |
|---|---|---|---|---|---|
| 13 | **Rate limiting da Bot API no gateway Go, antes do Node**: 10 chamadas/min por chave, 50 em atendimento — o gateway pode recusar com 429 sem acordar o harness | `docs/bot-api.md`: "429 more than ten calls in a minute for this key"; "409 … 50 API calls are being answered" | Menos trabalho no Node sob rajada de API; proteção contra abuso por tenant | Baixo — só replica limites já documentados; erro de contagem vira 429 indevido, mitigável com teste diferencial | ESTIMATIVA |
| 14 | **Validação de segredo de webhook no gateway**: o receiver só expõe `/health` e `/hooks/...`; o gateway pode validar o Bearer e descartar chamadas inválidas sem repassar | `docs/bot-api.md` + doc de automação: "The receiver exposes only health and secret hook routes. It does not expose the broader OpenMausBot API." | Menos requests chegando ao Node; borda mais barata | Baixo-Médio — o gateway precisa conhecer os segredos (ou delegar a validação ao Node e só fazer cache negativo curto) | ESTIMATIVA |
| 15 | **Cache do catálogo de modelos por engine**: o picker lê a lista live do CLI (`claude`, `codex`) e de `/v1/models` (Mistral etc.); o harness re-lê com frequência | `docs.openmausbot.com/docs/providers`: "Codex models come from the signed-in CLI's live model list"; "The model list refreshes from Mistral's /v1/models endpoint" | Menos spawns de CLI e menos chamadas HTTP por abertura do picker | Baixo-Médio — lista desatualizada se um modelo novo surgir; TTL curto (ex.: 15 min) + botão Refresh resolvem | ESTIMATIVA |
| 16 | **Não acordar o harness para `GET /api/events` sem cliente real**: o gateway já faz proxy SSE; somar a isso não abrir stream upstream quando não há cliente conectado | `gateway.go` (`handleEvents`): hoje cada `GET /api/events` abre (ou tenta abrir) o upstream | Menos streams ociosos no Node | Baixo | ESTIMATIVA |
| 17 | **Deduplicar o `upstreamOK()` do protótipo**: hoje cada `GET /api/events` sem upstream faz um probe HTTP; com upstream faz outro (o próprio proxy) | `gateway.go`: `upstreamOK()` é chamado por request em `handleEvents` | Menos 1 request interno por conexão SSE; latência menor no handshake | Baixo — trocar por sonda em background com TTL de poucos segundos | ESTIMATIVA (código lido, não medido) |
| 18 | **Acompanhar as extrações de rota do upstream** em vez de fazer lazy-load próprio: cada release já move handlers de `index.ts` para `server/routes/` | Commit `15d2d6a` (mensagem citada em § 1.2) | Boot/compile menores "de graça" a cada sync do fork; menos código nosso para manter | Baixo — é só manter o fork sincronizado | DOCUMENTADO (comportamento observado) |

Ordem sugerida (somando ao § 4 do documento anterior): **0 (medir) → 5 → 3 → 2 →
4 → 10 → 8 → 13 → 14 → 17 → 15 → 1 → 11 → 9 → 6 → 7 → 18 (contínuo)**.
Os itens 13, 14 e 17 são trabalho do gateway Go (fases 1–3 do plano); o 15 e
o 18 são trabalho no/harmonia com o upstream.

### 2.2 Lacunas do protótipo Go encontradas por revisão de código (fechar antes de produção)

O protótipo prova o conceito (ver `gateway-go-prototipo/README.md`). A
revisão de `gateway.go` nesta sessão encontrou **5 problemas que impedem uso
real** — nenhum deles invalida o desenho, mas todos precisam de correção nas
fases 1–2:

1. **Mint de pareamento sem autenticação (GAP DE SEGURANÇA).** `POST
   /api/auth/pairing` no protótipo minta código para qualquer chamador. No
   upstream, só quem já está autenticado (dono/dispositivo pareado) pode
   mintar (`desktopOwnedRefusal()` em `server/cli-pairing.ts`). Antes de
   expor o gateway, o mint precisa exigir a sessão do dono — ou delegar o
   mint ao Node (recomendado no `leveza-openmausbot.md` § 6.1: "preferir
   delegar ao Node até que o store Go prove ser confiável").
2. **Sessão do `redeem` não é reconhecida pelo Node.** O `redeem` do
   protótipo devolve `"session": "sess-..."` opaco, em memória. O harness
   Node não aceita essa sessão — o pareamento "funciona" no gateway e morre
   no primeiro request ao Node. Fase 2 precisa de uma destas: (a) delegar
   mint/redeem ao Node e o gateway só repassar; ou (b) store de sessões
   compartilhado (o Node lê o mesmo store — exige mudar o Node, não
   recomendado); ou (c) o gateway emitir um cookie que o Node valide (exige
   mudar o Node). **A opção (a) é a única sem tocar no upstream.**
3. **`GET /api/health` local mascara a queda do harness.** O protótipo
   responde `{"app":"openmausbot"}` mesmo com o Node morto — é o contrato
   certo para o cliente, mas o healthcheck do Docker (`curl -sf
   http://127.0.0.1:8799/api/health | grep -q openmausbot`) passaria a
   bater no gateway e ficaria verde para sempre, mesmo com o harness morto.
   Correção: o gateway expõe `/api/health` (contrato, para clientes) **e**
   um endpoint separado de deep-health (ex.: `/api/health/deep` ou
   `/_gateway/health`) que só responde 200 se o upstream responder; o
   healthcheck do container passa a olhar o deep-health — ou continua
   batendo direto no Node na porta 8799 por dentro do container.
4. **Store de pareamento em memória não sobrevive a restart.** Reiniciou o
   gateway, todos os códigos abertos morrem (o usuário com o link na mão
   recebe "no such pairing code"). Em produção: persistir em SQLite próprio
   do gateway (um arquivo por host, não por tenant) ou delegar ao Node
   (opção (a) do item 2 resolve os dois problemas de uma vez).
5. **Sem rate limiting no mint e sem roteamento por host.** `POST
   /api/auth/pairing` sem limite é vetor de abuso (encher o store de
   códigos). E o protótipo é single-tenant (`OMB_UPSTREAM` único): a Fase 1
   precisa da tabela host → upstream (`<tenant>.domínio` →
   `127.0.0.1:<porta-do-tenant>`) antes de servir o segundo tenant.

Nenhum destes é motivo para descartar o protótipo — todos estão no caminho
das fases já desenhadas (§ 6 do documento anterior). Mas **nenhum deles pode
ir para produção no estado atual**.

### 2.3 O que o gateway Go NÃO deve tentar (reforço)

- Não escrever em `registry.db`, `messages.db` ou `runtime.db` (dois
  escritores corrompem o SQLite; o Node é o dono dos dados).
- Não reimplementar sessões/cookies/PKCE/códigos por e-mail (Fase 5, só se
  as fases 1–4 provarem ganho real — e com revisão de segurança dedicada,
  porque erro aqui é breach, não bug).
- Não falar com engines (Claude/Codex/Grok), DuckDB, Composio, Boat ou
  `bot-box` — tudo continua no Node.
- Não aceitar `X-Forwarded-For` de fora: o gateway é quem assina os headers
  que o Node confia; um `X-Forwarded-For` forjado não pode virar "loopback
  trust" (o Node trata programa na própria máquina como dono).

## 3. Tabela consolidada — viável agora / médio prazo / NÃO fazer (velocidade)

### 3.1 Viável agora (configuração e borda; sem tocar no upstream)

| # | Ação | Referência |
|---|---|---|
| 0 | Medir 1 tenant Node puro (boot, RSS parado, RSS com 1 bot, latência de health e de pareamento) — baseline antes de tudo | `leveza-openmausbot.md` § 6.2 Fase 0 |
| 5 | Telemetria/check-in/logs no mínimo (`OMB_TELEMETRY=0`, `OMB_DAILY_CHECKIN=0`, rotação de NDJSON) | `leveza-openmausbot.md` § 4 item 5 |
| 3 | Heap/GC por plano (`--max-old-space-size` por plano; o launcher já dimensiona por cgroup) | § 4 item 3 |
| 2 | 1 gateway Go (ou 1 Caddy) por host roteando N tenants, em vez de 1 Caddy por tenant | § 4 item 2 + § 2.2 item 5 desta doc |
| 4 | Keep-alive do engine configurável por tenant (10 min hoje → menor no free) | § 4 item 4 |
| 10 | `OMB_BROWSER_MAX_RUNNING` menor no free | § 4 item 10 |
| 8 | Estáticos com `Cache-Control: immutable` + gzip/brotli pré-comprimido | § 4 item 8 |
| 13 | Rate limiting da Bot API no gateway (10/min por chave) | § 2.1 item 13 |
| 17 | Sonda de upstream em background com TTL, não por request | § 2.1 item 17 |
| — | Sincronizar o fork com o upstream (3 commits atrás; 0.1.201) antes de construir | § 1.1 |

### 3.2 Médio prazo (código próprio ou no fork; com teste de fumaça por item)

| # | Ação | Referência |
|---|---|---|
| 1 | Chrome opcional por tenant (imagem `server-slim` + download no 1º uso, ou sidecar `browser`) | § 4 item 1 |
| 11 | Skills embutidas sob demanda em vez de copiadas na imagem | § 4 item 11 |
| 9 | Confirmar e adiar workers que sobem no boot | § 4 item 9 |
| 6 | Lazy-load de rotas pesadas por grupo | § 4 item 6 |
| 7 | Quebrar `server/index.ts` em módulos (ou acompanhar as extrações do upstream) | § 4 item 7 + § 1.2 |
| 14 | Validação de segredo de webhook no gateway | § 2.1 item 14 |
| 15 | Cache do catálogo de modelos por engine (TTL curto + Refresh) | § 2.1 item 15 |
| 16 | Não abrir stream SSE upstream sem cliente | § 2.1 item 16 |
| F2–F4 | Fases 2–4 do gateway Go (pareamento delegado ao Node, SSE/webhooks, endpoints sem estado) | `leveza-openmausbot.md` § 6.2 |

### 3.3 NÃO fazer (velocidade) — com motivo

| Ação | Motivo |
|---|---|
| Reescrever o harness inteiro em Go | Meses de trabalho, alto risco; o "Gateway" é o harness inteiro (~150 módulos de rota, drivers, bancos, integrações). O ganho por tenant parado não paga o risco. Strangler-fig na borda, sim; rewrite, não. |
| Reescrever `server/drivers/` (Claude/Codex/Grok/ACP) em Go | Protocolos nativos (stream-JSON, JSON-RPC, ACP) + subprocessos + recovery; cada driver é um mundo e o upstream evolui rápido — divergência garantida. |
| Fazer o Go escrever nos bancos do Node | Dois escritores no mesmo SQLite/DuckDB corrompem dados. O Node é o dono dos dados; o gateway nunca escreve neles. |
| Migrar auth/sessões/PKCE para o Go na Fase 1–2 | Replicar regras de segurança é onde mora o breach. Só na Fase 5, se as fases 1–4 provarem ganho real. |
| Tirar o Chrome da imagem sem cache no volume | O 1º browse falha se o download falhar; sem cache, cada restart baixa de novo. Só com o mecanismo de cache pronto. |
| Desligar workers/doctor/backup para "aliviar" | São os mecanismos que mantêm o tenant íntegro (reparo de `messages.db`, backup, stall-watch). Desligar troca RAM por perda de dado. Adiar, não remover. |
| Cachear respostas da API ou do SSE no gateway | O SSE tem replay com narrowing por viewer (membro vê só o que pode ver); cachear vaza dado entre membros. O `hello`/replay ficam no Node. |
| Servir `/api/health` local sem deep-health | Mascara a queda do harness e quebra o healthcheck do Docker (ver § 2.2 item 3). |

---

# PARTE B — MAIS INTELIGENTE (não só bot de chat)

## 4. Tese: o OpenMausBot já é uma ferramenta de desenvolvimento — falta ligá-la

O OpenMausBot não é "um bot que responde no chat". Por baixo, cada bot é um
**agente de código real** (Claude Code, Codex, Grok Build ou outro CLI/ACP)
rodando num processo próprio, com pasta de trabalho, computador, memória,
skills, apps conectados, rotinas e três superfícies programáveis (MCP, Bot
API e CLI headless). A diferença entre "bot de chat" e "ferramenta de
desenvolvimento fora do comum" não é instalar nada novo — é **configurar por
instância** o que já existe. Esta seção documenta o que existe, onde se liga
e o que habilitar por instância.

Fontes desta seção (lidas hoje): `docs.openmausbot.com` (home, Agent
engines, Computers, Skills, Routines and webhooks, Threads/groups), README do
upstream, `docs/bot-api.md` (lido na íntegra), `docs/custom-engines.md` e
`docs/custom-mcp-servers.md` (via busca), release `v0.1.193`.

## 5. Os blocos de construção (o que existe)

### 5.1 Engines: 17+ motores, não só Claude/Codex

Confirmado em `docs.openmausbot.com/docs/providers` (lido hoje). Cada bot
pode usar um engine e um modelo diferente; dá para trocar o modelo
mid-conversation sem reescrever o histórico.

| Engine | Autenticação | Notas para dev |
|---|---|---|
| Claude | Login `claude` (`claude auth login`) ou Anthropic API key | Roda o Claude Code instalado via Claude Agent SDK oficial; tools, approvals, sessões, computer-use. **Suporta várias contas nomeadas** (Work/Personal) por bot. Novos bots Claude começam em Claude Sonnet 5.5. |
| Codex | Login do Codex CLI | Model discovery, approvals, steering, computer tools. Modelos live do CLI; fallback offline inclui GPT-6 Astra/Sol/Luna (disponibilidade não verificada). |
| Grok Build | Sign-in link do app ou `CURSOR_API_KEY` | SDK oficial que vem junto com o app; substitui os engines Grok e Cursor. Modelos live, steering, uso do plano. |
| GitHub Copilot | `copilot login` ou `COPILOT_GITHUB_TOKEN` | Driver ACP; modelos live do plano, cada um com o multiplicador de premium request. |
| Command Code | `cmd login` ou `COMMAND_CODE_API_KEY` | ACP; Ask = Standard mode (cada mudança espera aprovação); Full access = Bypass Permissions. |
| Kiro | `kiro-cli login` ou `KIRO_API_KEY` | ACP, engine V3; Ask desliga o Autopilot, Full access liga. |
| Devin | `devin auth login` ou `WINDSURF_API_KEY` | ACP; Full access = Bypass; demais níveis = Code mode (o mais restrito que ainda edita). |
| Kimi, Droid, Qwen, OpenCode, Antigravity | Login do CLI oficial | Todos via ACP; OpenCode descobre modelos Zen/Go/third-party/locais. |
| **Hermes** | Login do CLI Hermes | **Driver ACP — existe um engine Hermes nativo no OpenMausBot.** Relevante para o trabalho do Rafa com Hermes: um bot pode rodar sobre o CLI Hermes como qualquer outro engine. |
| Pi, OMP, Mistral Vibe | Login do CLI oficial | ACP; Mistral Vibe lista até Z.ai GLM 5.3 e Codestral. |
| API-model bots | Chave em Settings → AI → Other services | OpenRouter, Fireworks, DeepSeek, Mistral (API), OpenAI/Anthropic-compatible (qualquer base URL). **Não lançam CLI nem dão acesso a filesystem** — são só modelo via chat-completions. |
| Local (Ollama / LM Studio) | Endpoint local OpenAI-compatible | Modelo local, tráfego pode ficar todo em localhost. |
| Custom ACP | Entrada em `config.json` → `"instances"` | Qualquer CLI que fale ACP por stdio (`fx acp`, Zed-style, wrapper próprio, ZCode, CodeBuddy, Qoder…). Ver `docs/custom-engines.md`. |

Regras que valem para todos: **o login/assinatura é do usuário, não do
OpenMausBot** — o app nunca vê a senha nem o token de sign-in do Claude; a
cobrança é do provider (assinatura ou chave); um engine indisponível aparece
dimmed com o motivo, sem derrubar os outros (o driver desconhecido degrada
para "unavailable", nunca derruba a frota).

### 5.2 Pasta de trabalho por bot: o bot trabalha DENTRO de um repositório

Cada bot tem uma **working folder** (pasta de trabalho) — o contexto de
projeto e o lugar seguro onde ele trabalha. Na prática:

- O turno do bot roda confinado àquela pasta (e a `workspaces/<bot>`); o
  engine lê e edita arquivos ali com as ferramentas nativas do CLI
  (Claude Code / Codex), não com um "editor" do chat.
- Threads da Bot API trabalham numa pasta vazia própria, fora das conversas
  da pessoa (ver § 5.6).
- A pasta é configurável por bot e por chat: um chat pode trabalhar noutro
  lugar que o default do bot ("Works on", modo Advanced) sem mudar o bot.
- **Para desenvolvimento, a working folder é o repositório clonado.**
  É isto que transforma o bot em "dev": ele tem o código, o histórico de
  conversa, a memória e as skills do projeto no mesmo lugar.

### 5.3 Sandbox por bot: `bot-box` (bubblewrap) — ligado por padrão no servidor

Confirmado em `docs/bot-box.md` (via auditoria independente lida hoje) e no
release `v0.1.193`:

- **Desde a v0.1.193, servidores instalados com o instalador rodam o sandbox
  por padrão**: cada turno do bot roda numa sandbox bubblewrap sem privilégios
  — o engine, cada comando shell, os MCP servers e os proxies auxiliares
  vivem dentro da box daquele processo. O servidor, o banco, as settings,
  as pastas de outros bots e os processos de outros turnos ficam FORA.
- Dentro da box: `/usr`, `/etc` e `/opt` só-leitura; `HOME` gravável (os
  engines mantêm os logins); `~/.openmausbot` é substituído por uma pasta
  privada vazia; a pasta de trabalho do turno e `workspaces/<bot>` voltam
  leitura-escrita; `/tmp`, `/run`, `/dev` e `/proc` são namespaces privados.
- Rede: namespace com só loopback + duas pontes — um **egress proxy em
  127.0.0.1:3128** que recusa a própria máquina, a rede local, link-local, o
  serviço de metadados da cloud e a rede privada do Fly; e um **harness gate**
  que deixa a box alcançar só `/api/internal/` e responde 403 a todo o resto.
- Camadas: mount namespace, PID namespace, as duas pontes de rede, allow-list
  de ambiente, credential broker, filtro seccomp bloqueando 34 syscalls,
  `hidepid=invisible` no `/proc` do host, `/.fly` só-root. Self-check real:
  `node dist-server/bot-box/box-check.js` roda 23 checks numa box viva.
- **Atenção (auditoria de 2026-11-09, antes da 0.1.193):** fora da cloud do
  autor, a contenção era off por default. A 0.1.193 mudou isso para
  servidores instalados com o instalador — mas **servidores instalados antes
  precisam rodar o comando de install de novo** para ganhar o sandbox, e é
  preciso confirmar em Settings → Updates se está on e por quê.
- **Para o SaaS: `OMB_BOT_BOX=required`** (ver `compose.box.yaml`) é o que
  força a sandbox — bots nunca rodam fora dela se ela não conseguir subir.
  No nosso orquestrador, isto é configuração por tenant, não opcional.

### 5.4 Computador por bot: quatro backends, por bot e por chat

Confirmado em `docs.openmausbot.com/docs/computers` (lido hoje):

| Backend | Isolamento | Melhor para |
|---|---|---|
| This computer | Nenhum | Trabalhar com apps e arquivos locais com aprovação explícita |
| Local VM | Desktop containerizado | Trabalho repetível de browser/desktop na própria máquina |
| Boat cloud computer | Desktop Linux remoto hospedado (boat.dev, pago após trial) | Trabalho isolado sempre disponível |
| Self-hosted VPS (BYO) | Container hardenizado por SSH | Usar infraestrutura própria |

- O backend é o **"Works on"** do bot; pode mudar sem mudar o modelo. Um
  chat pode usar outro lugar que o default do bot (Advanced → `+` →
  "Works on"), ao mesmo tempo que outros chats do mesmo bot usam outro lugar.
- O painel Screen mostra frames ao vivo do agente trabalhando; desktops cloud
  suportados abrem um viewer interativo.
- O bot pode pedir sign-in num site com um card **Sign in needed** (nunca
  pede senha no chat): abre o computador/browser do bot com Take control;
  logins salvos (Vault, 1Password) são digitados pelo app, nunca vistos pelo
  bot.
- Navegador embutido: Chrome for Testing via `agent-browser` + CDP nativo
  (sem Playwright) + Cua Driver (Rust, certificado) para computer-use.

### 5.5 Skills: o bot aprende procedimentos reutilizáveis

Confirmado em `docs.openmausbot.com/docs/features/skills` (lido hoje) +
commit `6edbee7` (#9297):

- Uma skill é uma pasta com um `SKILL.md` (frontmatter `name` +
  `description` + procedimento). O bot a guarda para todas as conversas
  futuras em vez de reaprender.
- **Skills são instruções, não permissões**: dizem COMO fazer; nunca dão
  acesso a computador, pasta ou app. O acesso continua sendo o do bot.
- Por turno, o bot recebe um **índice** das skills ligadas (nome, descrição
  de uma linha, caminho) e lê o `SKILL.md` completo só quando a tarefa casa.
  **Limite do índice: no máximo 100 skills e 32.000 bytes por turno** — o
  resto é cortado com aviso. Skills demais e genéricas demais diluem o
  índice: poucas, específicas e bem descritas valem mais que muitas.
- Onde vivem: skills do bot (no perfil, com switch on/off por skill, e
  chegam desligadas quando importadas — ler antes de ligar); **skills
  library** (Settings → You and your bots → Skills, com Advanced mode, e
  `"features": { "skillsLibrary": true }` em `config.json` — não há switch
  na UI); skills do workspace, de departamentos, de dispositivos e pastas
  linkadas (novo na #9297, com página estilo Finder: arrastar, copiar,
  importar de GitHub / skills.sh / `npx skills add` / `.zip` / scripts).
- Skills que já existem no computador (Claude Code, Codex, Hermes,
  OpenClaw, Agents, Cursor) aparecem como locais só-leitura que podem ser
  copiados para dentro — **o que já existe no ecossistema do Rafa pode ser
  reaproveitado sem reescrever**.
- Comandos de chat: `/learn <o que ensinar>` redige uma skill a partir da
  conversa (para revisão); `/<nome-da-skill>` invoca uma skill em qualquer
  ponto da mensagem; `/setup` faz o bot se entrevistar e se configurar.
- Segurança: o scanner de revisão avisa sobre download pipado para shell,
  blob codificado longo e caracteres invisíveis (avisos, não bloqueio).
  Skill que o bot escreve pertence àquele bot até ser compartilhada com a
  library.

### 5.6 As três superfícies programáveis (o bot como API)

**a) Bot API — `POST /hooks/api/bots/<botId>/messages`** (lido na íntegra
hoje em `docs/bot-api.md`):

- Off por default, por bot (Bot settings → Access → Bot API). A chave é
  mostrada uma vez e guardada com hash; `New key` substitui; desligar
  esquece. Só quem pode editar o bot liga/desliga — cada ação é uma linha
  "Bot API" em Settings → Activity.
- Chamada: `Authorization: Bearer <key>`, corpo `{message (≤ 20.000
  chars), thread?, wait? (≤ 300 s, default 50)}`. Respostas: `200
  {reply, thread}`, `202 {status: "working"|"needs_approval"}`,
  `400/401/403/404/409/413/415/429 (10/min por chave)/502`.
- **O default é confinado**: a chamada roda em Ask, sem nenhuma allowance
  salva, sem shell, computador, browser, telefone, apps conectados, MCP ou
  data tools, e sem as ferramentas próprias do OpenMausBot. Não pode abrir
  thread, pedir a teammate, criar rotina/webhook, mudar o bot, escrever
  memória ou buscar outras conversas. Trabalha na pasta vazia da thread.
- **"Acts as me" (a chave que age como o dono):** off por default; o dono
  pode marcar a chave de um bot (só em servidor de uma pessoa só ou Cloud
  pessoal — nunca em Cloud de time nem workspace compartilhado, salvo
  `OMB_SHARED_WORKSPACE_FULL_ACCESS=1`). Aí a thread roda no nível de
  acesso do bot, com as allowances salvas, sem confinamento, com as tools do
  bot — **qualquer pessoa com essa chave faz o bot fazer tudo o que o nível
  dele permite. Tratar como a senha do dono.** Sem a marca, a chave
  continua confinada. A marca é lida a cada chamada; tirar a marca não para
  um turno já em curso.
- **Bot para bot entre servidores:** um bot num servidor entrega trabalho a
  um bot noutro servidor (Tailscale, LAN ou internet) pela Bot API dele;
  aparece como `remote-<id>` em `list_bots`; a chave fica em
  `remote-teammates.json` (modo 600), nunca é mostrada, logada ou posta em
  prompt; redirects não são seguidos. O bot que pede lê a thread a 30 s,
  60 s e depois a cada 120 s; o trabalho enviado nunca é reenviado (nem
  após restart — guardado em `remote-teammate-work.json`, até 30 dias).
- **Isto é a peça que liga o OpenMausBot ao Papi/OmniRoute**: qualquer app
  ou script manda trabalho a um bot por HTTP e lê a resposta — sem abrir o
  app. No nosso SaaS, a Bot API por bot é o que o cliente final (ou a Papi)
  usa para automatizar.

**b) Servidor MCP stdio (o OpenMausBot como ferramenta de outros agentes):**

- O app expõe um servidor MCP stdio para clientes externos (Claude
  Desktop, Cursor, etc.) com um **control plane deliberadamente limitado**:
  inspecionar bots e canais, ler/buscar páginas compactas de transcript,
  criar e configurar bots/canais/tasks, enviar trabalho, esperar conclusão,
  trocar modelos, interromper turnos.
- **Não expõe**: approval grants, deleção, settings arbitrárias,
  credenciais ou ciclo de vida do computador. Um cliente externo não pode
  aprovar as próprias ações arriscadas.
- Além disso, há o **MausBot MCP remoto**: `https://mcp.mausbot.com/mcp/move/<key>`
  — `claude mcp add --transport http mausbot <link>` — para entregar
  tarefas aos bots a partir de qualquer agente (Claude Code, Codex, Cursor,
  ChatGPT, Grok Bot).

**c) CLI headless (scripts e CI):**

- `openmausbot team apply team.yaml` instala um time inteiro de um arquivo
  (Markdown com frontmatter YAML — bots, canais, playbooks, rotinas
  pausadas; as rotinas chegam pausadas e as conexões desligadas até
  aprovação).
- `openmausbot run "Room Lead" "..." --export ./out` roda trabalho sem
  tela, com `--json` e exit codes que um script pode usar em branch.
- Pacotes de time prontos: BotMRR e `openmausbot-teams` (tela de revisão
  antes de criar).

### 5.7 Rotinas, automações e delegação (o time que trabalha sozinho)

Confirmado em `docs.openmausbot.com/docs/features/automation` (lido hoje):

- **Rotinas**: rodam uma vez, em intervalo repetido ou em dias da semana
  escolhidos (a cada 5 a 1.440 minutos). Cada run é uma execução nova com o
  modelo, permissões, tools e computador do bot. Recibos distinguem queued,
  active, waiting, completed, missed, failed, cancelled. O app precisa
  estar rodando quando a rotina vence (no servidor, sempre está).
- Cada run trabalha numa conversa própria, fora do caminho; só o resultado
  chega ao chat do bot (uma mensagem, com uma linha dizendo qual automação
  e quando rodou). Run sem nada a dizer fica quieta: sem mensagem, sem
  unread, sem notificação — o card diz **Nothing new**.
- **"Remember the last run"**: o run seguinte começa com o relatório do
  anterior (até 2.000 caracteres) — para QA, monitoramento e follow-ups que
  constroem sobre a última vez.
- **"Also run when OpenMausBot starts"** (Advanced): cobre rotinas cujo
  horário passou com o app fechado (uma vez por abertura, sem duplicar; um
  missed de mais de 12 h é coberto pelo run de startup).
- **O bot agenda, muda, pausa, retoma e apaga as próprias rotinas a partir
  do chat, sem pedir** — cada mudança aparece numa linha com **Undo**. Rotina
  para outro bot pede antes, salvo conversa com Full access.
- **Webhooks**: disparam o mesmo executor de tarefas por HTTP externo, no
  receiver dedicado (`127.0.0.1:8800`). **Eventos de app**: quando algo chega
  num app conectado (ex.: e-mail do Acme → redigir resposta); Gmail
  verificado a cada 15 min.
- **Delegação e times**: um Chief of Staff coordena teammates; grupos
  (rooms) com vários bots; o bot decide quem responde (roteamento com
  threshold calibrado); `/goal <texto>` faz o bot (ou o grupo) trabalhar
  até o objetivo estar completo; `/burst <texto>` divide um trabalho em
  partes que rodam ao mesmo tempo e depois funde os resultados;
  departamentos (Team Cloud) com visibilidade por membro e Lead.
- **Memória**: notas persistentes em Markdown com journal de mudanças,
  notas por tópico e recall; o bloco principal de memória carrega no máximo
  200 linhas ou 24.000 bytes por turno. A manutenção da memória é feita
  pelo modelo (envia texto ao provider do bot; um helper model opcional
  pode usar outro provider).

### 5.8 Apps conectados (Composio): o bot com mãos em 500+ serviços

Marketplace sobre Composio Sessions: Gmail, Slack, GitHub, Notion, Linear e
centenas de outros; OAuth uma vez e todos os bots podem usar como tools.
Detalhes confirmados hoje: bots não podem mais remover a conexão de um app
(commit `3d05444`, o HEAD do fork — só uma pessoa desconecta, em Apps);
dá para usar os apps já conectados no próprio projeto Composio (com a
própria project key); Whop, Agentcard e BubblaV têm cards próprios em Plugins.
Para dev: **o app GitHub conectado é o que deixa o bot abrir PR, comentar
issue, ler repo e acompanhar CI sem sair do chat**.

### 5.9 MCP no sentido inverso: os bots consomem servidores MCP

Confirmado em `docs/custom-mcp-servers.md` (lido hoje):

- Plugins → MCP servers → Add server: **comando local (stdio)** ou
  **URL remota** (Streamable HTTP; SSE só para servidor antigo que
  documente `/s
...[truncated 13571 chars]se
  `/sse`). "Paste config" aceita bloco `mcpServers` JSON (formato Claude
  Code / Cursor / Claude Desktop), `claude mcp add …`, linha `npx`/`uvx`/
  `docker run` ou link. Servidor novo chega desligado; **Test** faz o
  handshake e mostra as tools anunciadas.
- Por bot: Tools → Access → MCP servers restringe os servidores globais
  oferecidos àquele bot; **Tool selection** (`toolScope`) controla quais
  tools o Claude pode encontrar e chamar (ex.: manter `native:*` e somar
  `mcp:notes:find_note`). O Claude Code tem `ToolSearch` ligado por
  default no OpenMausBot.
- **Que engines alcançam que servidores** (doc atual): comando (stdio) —
  todos os engines; URL Streamable HTTP — Claude, Codex e ACP; URL SSE —
  Claude, Codex e ACP (o Codex ganhou SSE no doc mais recente; o doc mais
  antigo dizia que não). API-model bots: stdio sim, URL ainda não.
- **"Also use my Claude Code MCP servers"**: por default o bot Claude
  NÃO herda a config pessoal (`~/.claude`, skills, hooks,
  `~/.claude/CLAUDE.md`); com o switch ligado, passa a carregar os
  servidores MCP e conectores do Claude Code da máquina a cada mensagem
  (skills, hooks e `CLAUDE.md` pessoal continuam fora). Codex, por outro
  lado, sempre leu os MCP servers de `~/.codex/config.toml`.
- Um servidor por comando continua rodando entre as tasks do bot.

## 6. O que habilitar/configurar por instância (checklist para "poder de criar código")

Esta é a parte acionável: para cada tenant do SaaS, o que ligar e onde.
"Onde" usa os nomes da UI/docs confirmados hoje.

| # | Configuração | Onde / como | Efeito para dev |
|---|---|---|---|
| D1 | **Engine logado por bot** (Claude Code e/ou Codex; Grok Build vem junto) | `docker compose exec omb claude` / `codex` (login dentro do container, fica no volume `/data`); ou Settings → AI → Providers | Sem isto o bot não trabalha. Login pessoal = assinatura do cliente; chave de workspace (`OMB_ANTHROPIC_API_KEY` ou Settings → AI → Other services) = cobrança por token |
| D2 | **Working folder = repositório** | Bot settings → pasta de trabalho; apontar para o repo clonado no volume (ou repo por bot, um repo por bot) | O bot lê/edita código de verdade, com as tools nativas do CLI |
| D3 | **Sandbox obrigatória** | `OMB_BOT_BOX=required` no compose do tenant; confirmar em Settings → Updates que está on | O turno do bot não alcança settings, chaves, banco nem pastas de outros bots/tenants |
| D4 | **Modelo por bot** (ex.: Sonnet para codar, modelo menor/mais barato para rotina de triagem) | Model picker por bot; troca mid-conversation sem reescrever histórico | Custo e qualidade sob controle por função |
| D5 | **Computador por bot**: Local VM ou Boat para trabalho isolado; "This computer" só com opt-in explícito | Bot settings → Works on; por chat em Advanced → `+` → Works on | Browser/desktop real sem expor a máquina do tenant; navegador do bot para testar o que ele constrói |
| D6 | **Skills library ligada + skills de dev** | `"features": { "skillsLibrary": true }` em `config.json`; importar skills (repo conventions, review checklist, deploy runbook) via GitHub/skills.sh/`npx skills add`; atribuir por bot | O bot segue o procedimento da casa sem reaprender a cada conversa; respeitar o teto de 100 skills / 32 KB no índice |
| D7 | **MCP servers por bot** (GitHub, linear, etc.) | Plugins → MCP servers (Test antes de ligar) + Tools → Access → MCP servers por bot + `toolScope` | O bot usa as ferramentas dos serviços do cliente com escopo mínimo |
| D8 | **Apps conectados (Composio)**: GitHub no mínimo | Plugins → Apps; OAuth uma vez | PR, issue, CI e repo dentro do chat |
| D9 | **Rotinas de dev**: review diário, triagem de PR/issues, resumo de CI | Automations; bot cria as próprias rotinas por chat (com Undo); "Remember the last run" para QA/monitoramento | O time trabalha enquanto o cliente dorme; run quieto quando não há nada novo |
| D10 | **Bot API por bot (confinada)** para integrar com Papi/OmniRoute/scripts | Bot settings → Access → Bot API → "Let apps talk to this bot"; guardar a chave com hash (mostrada uma só vez) | Qualquer app manda trabalho ao bot por HTTP e lê a resposta; sem abrir o app |
| D11 | **"Acts as me" só no servidor do próprio dono, e só quando for preciso** | Bot API card → Acts as me (ou `POST /api/bots/<botId>/bot-api/acts-as-owner`) | Sem a marca, a chamada é confinada (sem shell/tools) — o default seguro. Com a marca, a chave vira a senha do dono: só marcar para o caso de uso que exige tools, e rodar a chave se vazar |
| D12 | **Chief of Staff + canais por projeto** | Criar bot Chief; canais Work/Personal/por projeto; `/goal` e `/burst` para trabalhos grandes | Delegação entre bots; um pedido vira trabalho coordenado, não uma resposta |
| D13 | **Memória e `SOUL.md` por bot** | Bot settings / perfil; `/learn` para transformar conversa em skill | O bot acumula contexto do projeto (decisões, padrões, donos) sem reexplicar |
| D14 | **Headless/CI**: `team apply` + `run --json` | CLI no container ou via Bot API a partir do CI | Instalar o time de dev de um arquivo; rodar tarefas em pipeline com exit code |
| D15 | **Telemetria mínima + limites por plano** | `OMB_TELEMETRY=0`, `OMB_DAILY_CHECKIN=0`, `OMB_BROWSER_MAX_RUNNING` por plano | Menos ruído e menos custo parado por tenant (ver Parte A) |

## 7. Receita pronta: um time de dev dentro de uma instância

Exemplo concreto de como uma instância vira ferramenta de desenvolvimento
(nomes e papéis são sugestão; os mecanismos são os documentados acima):

| Bot | Engine/modelo | Pasta | Computador | Skills / acesso |
|---|---|---|---|---|
| **Chief** (Chefe de equipe) | Claude Sonnet | — (coordena) | Off | Delega com `coordinate_bots`; `/goal` e `/burst` |
| **Arquiteto** | Claude (conta Work) | `workspaces/arquiteto` + repo | Local VM | Skill de conventions do repo; MCP GitHub (leitura) |
| **Dev** | Codex | repo clonado | Local VM ou Boat | Skill de estilo de código; GitHub app |
| **Revisor** | Claude Sonnet | repo (só leitura na rotina) | Off | Skill de review checklist; rotina diária "revisar PRs abertos" com "Remember the last run" |
| **QA / Monitor** | Modelo mais barato | repo | Off | Rotina a cada 6 h: rodar testes/CI e reportar só se falhar ("Nothing new" quando passa) |

Rotinas: revisão de PRs toda manhã (Revisor), resumo de CI após cada push
via webhook (QA), triagem de issues novas via evento de app GitHub.
Integração externa: Papi/OmniRoute chamam a Bot API do Dev (chave
confinada) para tarefas pontuais; o CI usa `openmausbot run --json`.
Tudo isto cabe numa instância só — o custo é o do § 1.4 do documento de
leveza (~1 GB parado + ~700 MB por bot trabalhando; 5 bots simultâneos
→ ~6 GB, números documentados pelo projeto).

## 8. Tabela consolidada — viável agora / médio prazo / NÃO fazer (lado inteligente)

### 8.1 Viável agora (só configuração do que já existe)

- D1–D15 do § 6, nesta ordem: D1 (engine) → D2 (pasta) → D3 (sandbox) →
  D4 (modelo) → D5 (computador) → D6 (skills) → D7/D8 (MCP/apps) → D9
  (rotinas) → D10 (Bot API confinada) → D12 (Chief/canais). D11 ("Acts as
  me") só depois de entender o risco, caso a caso.
- Sincronizar o fork (a página de skills da #9297 muda como se gerem
  skills por instância).
- Empacotar a receita do § 7 como **team file** (Markdown + frontmatter
  YAML) instalável por `openmausbot team apply` — é o formato portátil do
  projeto e vira o "template de time de dev" do SaaS.

### 8.2 Médio prazo (código nosso ou integração)

- **Orquestrador expondo a Bot API por tenant**: o painel do SaaS gera a
  chave por bot e entrega o `curl` pronto (a UI do OpenMausBot já mostra o
  comando com a chave; o painel só precisa expor isto por tenant).
- **Rotinas-padrão por plano** no provisionamento: criar as rotinas de dev
  (review diário, triagem) via API/CLI no momento em que o tenant nasce,
  em vez de deixar o cliente montar na mão.
- **Skills-padrão do SaaS** na library: conventions, review checklist e
  runbook de deploy como skills importáveis por tenant (respeitando o teto
  de 100 skills / 32 KB no índice por turno).
- **Gateway Go com rate limiting da Bot API** (item 13, § 2.1) e validação
  de webhook (item 14) — a borda protege o harness antes do Node.
- **MCP remoto por tenant** (link `mcp.mausbot.com`-style próprio, se o
  projeto permitir; senão, documentar o link do MausBot MCP) para o
  cliente entregar tarefas aos bots a partir do Claude Code/Cursor dele.
- **Bot remoto entre tenants** (Bot API cross-server, § 5.6a) para um bot
  de um tenant pedir trabalho a um bot especialista noutro tenant — só
  com chaves guardadas em `remote-teammates.json` (modo 600) e sem
  reenvio.

### 8.3 NÃO fazer (lado inteligente) — com motivo

| Ação | Motivo |
|---|---|
| Marcar "Acts as me" por default em todas as chaves da Bot API | A chave vira a senha do dono: quem a tiver faz o bot fazer tudo o que o nível dele permite (shell, tools, teammates). O default confinado existe por motivo; marcar só caso a caso, em servidor de uma pessoa só. |
| Dar a um bot "Full access" + computador "This computer" + "Acts as me" ao mesmo tempo num tenant compartilhado | Combinação máxima de poder sem fronteira: qualquer chamada com a chave roda sem confinamento na máquina do tenant. Em tenant compartilhado é proibido pelo próprio projeto. |
| Encher o bot de skills (100+ genéricas) | O índice por turno é no máximo 100 skills / 32 KB — o resto é cortado com aviso e o bot perde as skills que importam. Poucas e específicas valem mais. |
| Ligar "Also use my Claude Code MCP servers" por default | Herda a config pessoal inteira (`~/.claude`) para todos os bots do tenant, incluindo servidores que o dono não revisou para aquele bot. Ligar só onde for preciso, por bot. |
| Usar API-model bots (só modelo, sem CLI) esperando que codem | Eles não lançam CLI nem têm acesso a filesystem — são só chat-completions. Para codar, o bot precisa de um engine CLI/ACP com working folder. |
| Tratar skill como permissão | Skill diz COMO fazer, nunca dá acesso. Dar skill de deploy a um bot sem acesso ao computador não o faz deployar — e dar acesso sem skill o faz deployar errado. Os dois lados precisam estar certos. |
| Confiar que rotina "roda sozinha" sem o servidor no ar | Rotina local só dispara com o OpenMausBot rodando. No SaaS isto é garantido pelo container always-on — mas pausar o container pausa as rotinas; o painel precisa mostrar isto. |
| Expor a Bot API sem rate limit no gateway | 10 chamadas/min por chave é o limite do upstream; sem enforcement na borda, uma rajada acorda o harness à toa (item 13). |
| Reescrever o sistema de skills/rotinas/MCP no orquestrador | Já existem, com UI, testes e evolução diária no upstream. O orquestrador só precisa expô-los e provisioná-los por tenant. |

---

## 9. O que ainda precisa de validação na VPS (nada disto foi testado)

Checklist para a primeira sessão com Docker + SSH liberados. Nada abaixo
foi medido — são os portões que separam "análise" de "afirmado".

**Fase 0 — baseline (antes de qualquer otimização):**
1. Subir 1 tenant com a imagem oficial (`ghcr.io/milind-soni/openmausbot:latest`, ou build do fork) e medir: tempo até o health ficar verde, RSS parado, RSS com 1 bot trabalhando, latência de `GET /api/health` e de 1 pareamento.
2. Confirmar os números documentados (~1 GB parado, ~700 MB por bot, keep-alive de 10 min do engine) na VPS real — e anotar a diferença.
3. Confirmar que `server/index.ts` e as rotas se comportam como lido (health exato, SSE `hello` + replay, pareamento uso único + expiração).

**Leveza:**
4. Medir tamanho da imagem e tempo de build; confirmar que o Chrome é a maior camada (item 1).
5. Testar `OMB_BOT_BOX=required` no tenant: confirmar que bots rodam na sandbox e que o 1º browse funciona (ou falha com mensagem clara).
6. Testar `OMB_TELEMETRY=0`, `OMB_DAILY_CHECKIN=0`, heap por plano e `OMB_BROWSER_MAX_RUNNING=1` no free — medir diferença de RSS.
7. Testar Caddy compartilhado / gateway Go por host com 2 tenants (roteamento por host, isolamento de pareamento entre tenants, 502 quando um upstream cai).

**Gateway Go (fases 1–4):**
8. Reinstalar o Go na VPS (ou no container de build) e rodar `go test ./...` no protótipo — os testes não foram re-executados nesta sessão.
9. Teste diferencial: mesma requisição no Node puro e no Node atrás do Go; status, headers (exceto `Date`) e corpo idênticos — sobre endpoints públicos + Bot API + webhooks.
10. Teste de fumaça fim a fim atrás do gateway: subir, parear, criar 1 bot, mandar 1 mensagem, receber pelo SSE, pausar/retomar o container.
11. Teste de segurança: código de pareamento de um tenant não abre sessão noutro; `X-Forwarded-For` forjado não vira loopback trust; mint de pareamento exige dono (gap do § 2.2 item 1 fechado); deep-health distingue gateway vivo de harness morto (§ 2.2 item 3).

**Lado inteligente:**
12. Criar 1 bot dev com working folder num repo clonado, engine Claude logado, sandbox on, e mandar uma tarefa real de código (ex.: criar um endpoint + teste) — medir tempo, custo (usage ledger) e qualidade do diff.
13. Ligar a skills library (`"features": { "skillsLibrary": true }`) e importar 2–3 skills (uma via GitHub, uma escrita pelo bot com `/learn`) — confirmar que entram no índice do turno e que o teto de 100/32 KB se comporta como documentado.
14. Ligar a Bot API (confinada) e chamar `POST /hooks/api/bots/<id>/messages` com `wait=50` a partir de um script — confirmar 200/202, 429 acima de 10/min e `needs_approval` quando o bot pede aprovação.
15. Criar 1 rotina (review diário) com "Remember the last run" e 1 webhook trigger — confirmar que o run quieto ("Nothing new") não gera mensagem e que o run com achado chega ao chat.
16. Conectar o app GitHub via Composio e 1 MCP server (stdio) — confirmar que o bot usa ambos e que o `toolScope` restringe como documentado.

## 10. Resumo executivo

- **Mais rápido:** a análise de leveza continua válida; o upstream confirmou a tese ao extrair handlers do `index.ts` por conta própria (há um size cap no arquivo). Novidades desta sessão: rate limiting da Bot API e validação de webhook no gateway, cache do catálogo de modelos, sonda de upstream em background e acompanhar as extrações do upstream. **5 gaps do protótipo Go precisam de correção antes de produção** — o mais grave é o mint de pareamento sem autenticação; e o `redeem` devolve uma sessão que o Node não reconhece, por isso a Fase 2 deve delegar o pareamento ao Node.
- **Mais inteligente:** o OpenMausBot já é uma ferramenta de dev — 17+ engines (incluindo um engine **Hermes** ACP nativo), pasta de trabalho por bot, sandbox bubblewrap (on por default em servidores novos desde a 0.1.193, forçável com `OMB_BOT_BOX=required`), 4 backends de computador, skills com library, rotinas/webhooks/eventos de app, MCP nos dois sentidos (bots consomem; clientes externos orquestram), Bot API (confinada por default; "Acts as me" é a senha do dono) e CLI headless (`team apply`, `run --json`). O trabalho do SaaS é **ligar e provisionar isto por tenant** (checklist D1–D15 e receita do § 7), não construir nada disso.
- **Próximo passo:** sincronizar o fork (3 commits atrás, 0.1.201) e rodar a Fase 0 na VPS — medir 1 tenant Node puro antes de qualquer otimização ou gateway em produção.

## 11. Fontes

- Fork: `rafacpti23/openmausbot`, HEAD `3d05444ccdc2` (2026-12-09 17:04 UTC) — verificado via API do GitHub hoje.
- Upstream: `milind-soni/OpenMausBot`, HEAD `ad8f542fead4` (2026-12-10 05:05 UTC); commits `6edbee7519b5` (#9297), `cc4c43608dd5` (#9311, 0.1.201), `ad8f542fead4` (#9315) — API do GitHub hoje.
- `server/index.ts`: 1.175.901 bytes no `main` hoje (API do GitHub); `server/drivers/` listado via API (subpasta `acp/`, `agents-*.ts`).
- `docs.openmausbot.com`: home, `/docs/providers` (Agent engines), `/docs/computers`, `/docs/features/skills`, `/docs/features/automation`, `/docs/features/chat-and-teams` — lidos hoje.
- `docs/bot-api.md` (upstream `main`) — lido na íntegra hoje.
- `docs/custom-engines.md`, `docs/custom-mcp-servers.md` — via busca, lidos hoje.
- Release `v0.1.193` (sandbox on por default em servidores instalados; Sonnet 5.5 default; MCP Entra ID) — via busca hoje.
- `docs/bot-box.md` — via auditoria independente (solosoft.dev, 2026-11-09) lida hoje; 23 checks, seccomp 34 syscalls, egress proxy :3128.
- `gateway-go-prototipo/gateway.go` + `README.md` — revisão de código hoje (gaps do § 2.2 encontrados por leitura; testes não re-executados — Go ausente nesta VM).
- Documentos anteriores: `leveza-openmausbot.md`, `openmausbot-notas.md`, `gateway-go-prototipo/`, `PLANO.md`.
