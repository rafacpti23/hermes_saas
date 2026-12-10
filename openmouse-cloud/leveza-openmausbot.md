# Leveza do Gateway OpenMausBot — análise + plano Go

Data: 2026-12-10. Método: só leitura do fork `rafacpti23/openmausbot`
(HEAD `3d05444ccdc2`), via conector GitHub + leitura de `server/index.ts`
via fetch do raw. Nada foi alterado no fork, nenhum container subiu, nenhum
teste de carga rodou no upstream. Documento-irmão com as notas gerais:
`openmausbot-notas.md`.

Regra do Rafa, respeitada em tudo aqui: **nada de cortar funcionalidade —
só otimização**. Todo ganho abaixo é estimado até prova em contrário, e está
marcado como tal.

---

## 0. Primeiro, um esclarecimento: não existe um componente chamado "Gateway"

Antes de pesar qualquer coisa, é preciso dizer isto com clareza, porque muda
o desenho:

- A busca por `gateway` no código do repo retornou **0 resultados**, e em
  `docs/self-hosting.md` (133 KB, lido na íntegra) a palavra aparece só
  **2 vezes**: uma como "a gateway" (um provider OpenAI-compatible qualquer)
  e outra como "Hermes Agent Telegram gateway" (a porta de entrada externa de
  um bot Hermes — fora do OpenMausBot).
- Ou seja: **não há um módulo, pasta, serviço ou binário chamado Gateway no
  OpenMausBot.**

O que o Rafa chama de "Gateway" é, na prática, a **camada servidora que fica
entre o usuário e os bots/LLMs em cada instância** — aquilo que o SaaS vai
expor por tenant e que entrega a URL de pareamento. Nesta análise, "Gateway"
= esse conjunto, e cada item abaixo diz exatamente de qual parte está falando:

| Parte | O quê | Arquivos |
|---|---|---|
| **Harness server** | O servidor HTTP Node que é dono dos agentes | `server/index.ts`, `server/harness/`, `server/routes/`, `server/drivers/` |
| **Edge** | TLS + login na borda | Caddy (`deploy/Caddyfile`, `deploy/local/Caddyfile`) + sockets Unix |
| **Pareamento/auth** | Códigos, sessões, sign-in | `server/cli-pairing.ts`, `server/routes/pairing-code.ts`, `pair-extension.ts`, `member-code.ts`, `email-sign-in.ts` |
| **Relay (telefone)** | Relay p/ parear o celular por QR | `relay/` (Node e Rust) |
| **Webhook receiver** | Recebe webhooks e Bot API | porta 8800, `OMB_WEBHOOK_PORT`, `docs/bot-api.md` |
| **Drivers/engines** | Falam com os LLMs | `server/drivers/` (Claude/Codex/Grok Build/ACP), CLIs `claude`/`codex` |

Se o Rafa, ao dizer "Gateway", queria dizer só uma dessas partes (por
exemplo, só o relay ou só o `serve`), o foco muda — mas a análise abaixo
cobre todas, e o plano Go (§ 6) começa pela borda, que é a parte que dá para
trocar sem tocar no resto.

---

## 1. O que o Gateway é e como funciona

### 1.1 O fluxo de uma requisição

```
usuário (navegador / app desktop / celular / webhook)
  → Caddy (TLS, :80/:443) — ou direto no :8799 em loopback
  → socket Unix /run/openmausbot/http.sock  (OMB_TUNNEL_SOCKET)
  → harness server Node em 127.0.0.1:8799 (OMB_PORT)
  → gate de autenticação (loopback trust ou sessão por cookie)
  → dispatchRoutes() → ~150 módulos em server/routes/ + ifs em index.ts
  → registry/bus (server/harness/) → driver (server/drivers/)
  → engine: CLI claude / codex / Grok Build SDK (subprocesso)
  → resposta volta como JSON, ou como stream SSE em /api/events
```

Detalhes confirmados no código:

- **HTTP sem framework.** O servidor usa `node:http` puro
  (`server/harness/http.ts`, 3.172 bytes): helpers próprios `json()` /
  `readBody()` (limite de corpo 1 MB, 413 se passar), gzip nas respostas do
  túnel (`tunnel-gzip.ts`). Não há Express/Fastify — a camada HTTP em si já
  é fina.
- **Roteamento por if-chain gigante.** `server/index.ts` tem **1.175.263
  bytes / 31.604 linhas** (o `get_file_contents` recusou exibir: "File
  server/index.ts is too large to display (1175263 bytes)"). O roteamento é
  uma cadeia de `if (method === "GET" && path === "/api/...")` a partir da
  linha ~26240, e a partir de L26604 os módulos de rota são tentados via
  `dispatchRoutes(ROUTES, ...)` — com o comentário "Route modules are tried
  here, behind the gate; do not add route `if`s below."
- **Gate de autenticação.** Antes de qualquer rota: loopback = dono
  ("a program on that machine counts as its owner"); fora de loopback, só
  com sessão (cookie). Requisição sem auth em `/api/*` (exceto as públicas)
  recebe o erro do gate (L26545). Sessões têm id, label, scopes, expiração,
  `via`, e podem ser listadas/revogadas (`GET/DELETE /api/auth/sessions`).
- **Eventos por SSE, não WebSocket.** `GET /api/events` (L30470) abre o feed
  via `openEventFeed()`. O primeiro frame é sempre `hello` com
  `{"kind":"hello","cursor":"<STREAM_ID>:<seq>","resumed":bool}` (L30501), e
  há **replay**: o cliente manda `Last-Event-ID` ou `?since=` e o servidor
  reenvia do buffer o que o cliente perdeu, desde que o buffer cubra o cursor
  (L30493-30515). Cada cliente tem sua "view" (membro vê só o que pode ver).
  O app dobra esse único stream SSE no estado (README).
- **Estáticos servidos pelo próprio servidor.** Qualquer `GET` fora de
  `/api/` e `/.well-known/` cai em `serveStatic(res, path, STATIC_DIR, req)`
  (L26317) — o `dist/` (UI web) sai do mesmo processo.
- **Dados.** SQLite (`node:sqlite`: `messages.db`, `registry.db`,
  `runtime.db` com `assignments`/`assignment_events`/`inbox` — ver
  `docs/runtime-contract.md`) + DuckDB nativo (`@duckdb/node-api`,
  `dist-native/duckdb`) para o motor de dados. `config.json` + `config.ts`
  (69.730 bytes) guardam a configuração do workspace.

### 1.2 Pareamento (o coração do SaaS)

Confirmado em `server/cli-pairing.ts` (9.607 bytes) e `server/index.ts`:

- `openmausbot pair` (ou `docker compose exec omb openmausbot pair`) minta
  um código e imprime: `Pairing code <código> works once, until <hora> ·
  <escopo>` + link + QR (`qrcode-terminal`).
- **O código é de uso único e tem expiração de 10 min** (texto "works once, until…";
  `untilText()` formata "11:22" / "tomorrow 11:22"; prazo de 10 min segundo
  docs.openmausbot.com; ex. de código: `RR8Y-BLR6-H939`).
- O link é `<publicUrl>/pair#code=…` (ex.: `https://<DOMÍNIO>/pair#code=…`).
  O `#code=` é fragmento: o navegador não o envia ao servidor; a página
  `/pair` lê o fragmento em JS.
- No servidor, o pareamento vive em `POST /api/auth/pairing`
  (`createPairingCode`, L26677), `GET /api/auth/pairing` (lista os abertos +
  `publicUrl`, L26685), `DELETE /api/auth/pairing/:id` (cancela, L26688).
  Só quem já está autenticado (dono/dispositivo pareado) pode mintar — ver
  `desktopOwnedRefusal()` em `cli-pairing.ts`.
- Outras rotas de entrada: `/pair` (página), `/pair/extension` (PKCE p/
  extensão Chrome), `/api/auth/extension-login`, `/api/auth/member-code`
  (código próprio de membro), `/api/auth/stream-ticket` (ticket p/ o SSE),
  `/api/auth/logout`, `/api/auth/session`, `/.well-known/openmausbot/environment`
  (descritor do ambiente, usado pelo `serve --public-url` para confirmar que
  a URL responde com o id deste servidor), `/api/brand` (nome/ícone p/ a tela
  de sign-in) e `GET /api/health` público.
- **Health exato** (L26531-26533): `GET /api/health` sem auth devolve
  `{"app":"openmausbot"}` — é o que o healthcheck do Docker procura
  (`curl -sf http://127.0.0.1:8799/api/health | grep -q openmausbot`).
- Celular: `OMB_PHONE_RELAY=1` + `openmausbot login --relay` → pareamento
  por QR passa pelo **MausBot Relay** (`relay/`, ver § 3).

### 1.3 Roteamento de mensagens e conexão com LLMs

- Uma mensagem do usuário vira um "turn" no `coordinator.ts` / runtime
  (`docs/runtime-contract.md`): registro `Assignment` (árvore root/pai,
  origem `person|routine|outside`, assignee bot+thread, modo
  `work|consult|notify`), com trilha de auditoria append-only.
- O **registry** (`server/harness/registry.ts`, 41.681 bytes) mapeia configs
  → instâncias vivas de engines; o **bus** (`server/harness/bus.ts`, 15.259
  bytes) faz fan-in dos eventos de todos os drivers num único stream.
- Os **drivers** (`server/drivers/`, dezenas de arquivos; `agents-call.ts`
  58.339 bytes, `agents-catalog.ts` 70.211 bytes) falam o protocolo nativo de
  cada provider: Claude e Codex via seus CLIs (stream-JSON / JSON-RPC),
  engines ACP, Grok Build via SDK num processo próprio dirigido por ACP.
  Driver desconhecido degrada para "unavailable", nunca derruba a frota.
- **LLM por workspace, 3 formas** (confirmado em `docs/self-hosting.md`):
  1. login pessoal dos CLIs (`docker compose exec omb claude`, ou Settings →
     AI → Providers; Codex por device-code, Claude por sign-in web + código);
  2. chave de API do workspace (Anthropic via `OMB_ANTHROPIC_API_KEY` — o
     `ANTHROPIC_API_KEY` do ambiente é deliberadamente ignorado; chave
     OpenAI-compatible + base URL, default OpenRouter; chave xAI);
  3. engines embutidos no build (`ENGINES="@anthropic-ai/claude-code
     @openai/codex"` — a imagem publicada **não** traz nenhum).
- **Webhooks / Bot API**: receptor dedicado em `127.0.0.1:8800`
  (`OMB_WEBHOOK_PORT`, só `/health` e `/hooks/...`). Bot API por bot:
  `POST /hooks/api/bots/<botId>/messages` (Bearer key, `wait` até 300 s,
  respostas 200/202 `working`/`needs_approval`, limites: 10 chamadas/min por
  chave, 50 em atendimento, corpo ≤ 256 KB — `docs/bot-api.md`).

### 1.4 Processos em tempo de execução (por instância)

- `tini` (PID 1) → `server-launcher.js` (supervisor; reinicia o servidor no
  lugar quando ele pede, sem derrubar o container) → `index.js` (harness) →
  workers (`message-search`, `text-changes`, `lending-memory`,
  `routine-script`, `doctor-quick-check`, `stall-watch`, `workspace-backup`,
  `cloud-backup-db-snapshot` — entry points em `scripts/bundle-server.mjs`)
  → subprocessos dos engines (`claude`/`codex`, um por bot trabalhando) →
  Chrome (só quando um bot navega) → Caddy (container separado, via sockets).
- Números **documentados pelo próprio projeto** (docs/self-hosting.md,
  "Running on a container platform" — não medidos por mim): servidor parado
  ~1 GB RAM e ~20 threads; cada bot trabalhando ~700 MB e ~45 processos
  (orçamento de ~80 por bot); cada navegador aberto ~400 MB e ~165 processos.
  Referência: 5 bots simultâneos → 1.024 processos e 6 GB; 10 → 2.048 e
  10 GB; 20 → 4.096 e 18 GB. Um engine fica carregado 10 min após o último
  turno do bot.

---

## 2. O que faz o Gateway pesar (com evidência)

Nada abaixo foi medido com o servidor rodando — é leitura de código, Dockerfile
e docs. Ganho de cada item: **estimativa, não medido** (salvo indicação).

### 2.1 O monolito `server/index.ts` — 1,17 MB / 31.604 linhas

- **Evidência**: `get_file_contents` recusou exibir ("1175263 bytes");
  `browser.open` no raw mostra "viewing lines [0 - 259] of 31604".
- **Por que pesa**: um único arquivo com imports de centenas de módulos
  (as primeiras ~260 linhas são quase só `import`), todo o roteamento e
  boa parte da lógica HTTP. Custo no boot: parse + compilação desse arquivo
  (o projeto já mitiga com cache de compilação do Node no volume —
  `OMB_SERVER_COMPILE_CACHE`, `server-launcher.ts` — ver § 3), e custo
  cognitivo/manutenção: qualquer mudança no Gateway toca esse arquivo.
- **Não é peso de RAM em si** (depois de compilado, é código como outro
  qualquer), mas é o maior gargalo de **tempo de boot e de build**, e impede
  carregar só parte do servidor.

### 2.2 A superfície de rotas — ~150 módulos em `server/routes/`

- **Evidência**: listagem de `server/routes/` — **298 arquivos**, ~150
  módulos de rota (o resto é teste). Maiores: `bot-messages.ts` 66.081,
  `bot-patch.ts` 57.615, `instances.ts` 50.998, `channels.ts` 48.397,
  `config.ts` 48.803, `bot-link.ts` 36.221, `threads.ts` 37.800,
  `tasks.ts` 35.878.
- **Por que pesa**: tudo é importado e registrado no boot do servidor, mesmo
  para um tenant que só usa chat + pareamento. Não há lazy-loading de rotas
  (os imports de `index.ts` são estáticos; só `vega`/`imapflow`/`nodemailer`/
  `undici` são dynamic imports adiados — `scripts/bundle-server.mjs`).

### 2.3 O bundle do servidor e suas dependências pesadas

- **Evidência**: `package.json` (deps) + `scripts/bundle-server.mjs`
  (esbuild empacota os entry points em `dist-server`, sem `node_modules`).
- Dependências pesadas que vão para o bundle/imagem: `@duckdb/node-api`
  (binário nativo por arquitetura, `dist-native/duckdb`), `@trycua/cua-driver`
  0.63.3 (automação nativa), `vega`/`vega-lite` (gráficos),
  `pdfjs-dist` (PDF), `mermaid`, `shiki` (highlight), `xlsx`, `imapflow` +
  `nodemailer` (e-mail), `posthog-js` (telemetria), `jose` (JWT/HPKE),
  `zod`, `ws`, `undici`.
- **Por que pesa**: tamanho da imagem e do bundle, tempo de build e memória
  de build. O build da UI web precisa de
  `NODE_OPTIONS=--max-old-space-size=6144` (`Dockerfile`) — ou seja, o build
  por si só exige ~6 GB de heap. O build da imagem precisa de ~6 GB de RAM
  (docs).

### 2.4 Chrome + navegador embutido na imagem

- **Evidência**: `Dockerfile`, estágio `runtime` — `agent-browser@0.45.0` +
  Chrome for Testing + ~30 bibliotecas de sistema (`libgtk-3-0`, `libnss3`,
  `libatk-*`, `libcups2`, `libgbm1`, `fonts-noto-cjk`,
  `fonts-noto-color-emoji`, `fonts-freefont-ttf`, etc.). O próprio
  `Dockerfile` comenta que o Chrome é instalado para o navegador dos bots.
- **Por que pesa**: é quase certamente a maior camada da imagem (navegador +
  libs gráficas num servidor que, para muitos tenants, nunca abre um
  navegador). O Chrome só roda quando um bot navega — mas **vem sempre**.
  Em ARM64 o Chrome for Testing nem existe e o build usa o Chromium do
  Debian. `shm_size: 512m` no compose é por causa do Chrome.
- Em tempo de execução, cada navegador aberto custa ~400 MB e ~165 processos
  (documentado pelo upstream), com teto configurável (`OMB_BROWSER_MAX_RUNNING`).

### 2.5 Engines: um processo (pesado) por bot trabalhando

- **Evidência**: docs/self-hosting.md — cada bot trabalhando segura um engine
  + helpers (~700 MB, ~45 processos, contar ~80); engine fica carregado 10
  min após o último turno.
- **Por que pesa**: é o maior custo variável por tenant. 5 bots simultâneos
  já pedem 6 GB. Não é "gordura" — é o trabalho em si — mas o keep-alive de
  10 min e a ausência de um teto por tenant (só global) fazem o custo parado
  subir com o número de bots.

### 2.6 Caddy como sidecar por tenant + cloudflared na cloud-home

- **Evidência**: `compose.yaml` e `deploy/docker-compose.yml` — 1 Caddy por
  tenant; `Dockerfile` target `cloud-home` embute Caddy + `cloudflared`.
- **Por que pesa**: 1 processo Caddy + volumes `caddy_data`/`caddy_config`
  por tenant. É pouco por tenant (~dezenas de MB), mas multiplica por N
  tenants e é 100% duplicado (mesmo binário, mesma config-base).

### 2.7 Workers, telemetria, logs e tarefas de fundo

- **Workers**: 8+ entry points de worker em `scripts/bundle-server.mjs`
  (`message-search`, `text-changes`, `lending-memory`, `routine-script`,
  `doctor-quick-check`, `stall-watch`, `workspace-backup`,
  `cloud-backup-db-snapshot`). Nem todos sobem no boot — a maioria é sob
  demanda — mas todos são empacotados e carregáveis. (**A verificar** quais
  sobem no boot; não afirmado.)
- **Telemetria**: `posthog-js` + `daily-checkin.ts` (1 evento/dia) + envio de
  eventos anônimos de uso e de reports de bug. Desligável
  (`OMB_TELEMETRY=0`, `OMB_DAILY_CHECKIN=0`, `OMB_OFF_THE_GRID=1`), mas
  ligado por padrão.
- **Logs**: transcripts e eventos em NDJSON por thread, decision log,
  admin audit (`beginAdminAudit` em `index.ts`), audit do fleet em
  `/var/log/openmausbot/fleet.jsonl`. Volume de escrita em disco contínuo.
- **Polling**: Composio app-events por long-poll (o app coleta a fila; Gmail
  verificado a cada 15 min); `doctor` com checkpoint de `messages.db`;
  `update-check` periódico.

### 2.8 O que NÃO pesa (para não otimizar o que já está bom)

- **Node_modules não vai para a imagem**: o bundle esbuild gera `dist-server`
  autocontido; `.dockerignore` exclui `node_modules`, `dist*`, `.git`,
  `docs`, `relay`, `evals`, `third_party`, `ios`, `android`, e **todos os
  testes** (`**/*.test.ts`, `**/*.node-test.mjs` — ~11 MB, segundo o próprio
  `.dockerignore`).
- **Electron não vai para a imagem do servidor**: `ELECTRON_SKIP_BINARY_DOWNLOAD=1`
  no build; a imagem é só servidor + UI web.
- **O servidor já dimensiona o heap ao cgroup** (`server-launcher.ts`:
  `heapSizeArgs(boxMemory().cgroupLimit, ...)`) — não estoura o limite do
  container por padrão.
- **O Relay já é leve e já tem versão nativa**: `relay/` tem 13 arquivos
  (~50 KB no total), uma única dependência (`ws`), imagem `distroless`
  Node e **reimplementação em Rust** (`relay/Dockerfile.rust`,
  `relay/rust/`, com `load/compare.ts` comparando Node vs Rust). É o
  precedente interno de "reescrever a borda em linguagem nativa sem tocar no
  resto" — ver § 5.
- **O build já é multi-stage com cache de camadas**: Chrome e engines ficam
  em camadas abaixo do código do app, então uma mudança de código só
  rebaixa as camadas pequenas (`Dockerfile`, comentários no topo).

---

## 3. O que já é leve no Gateway (não mexer)

- HTTP em `node:http` puro, sem framework (`server/harness/http.ts`).
- Cache de compilação do Node persistido no volume (`OMB_SERVER_COMPILE_CACHE`,
  `server-launcher.ts` — container reiniciado reaproveita o bundle compilado).
- Sockets Unix entre Caddy e servidor (`OMB_TUNNEL_SOCKET` /
  `OMB_WEBHOOK_SOCKET`) em tmpfs de 1 MB — sem porta exposta, sem TCP extra.
- `tini` como PID 1 recolhendo zumbis dos engines/navegadores.
- Chrome com shared memory em `/tmp` quando `/dev/shm` < 512 MB (nada a
  configurar; `server/browser/chrome/shm.ts`).
- `OMB_BROWSER_MAX_RUNNING` limita navegadores (máx. 40% do limite de
  processos/memória).
- Telemetria e check-in desligáveis por variável (`OMB_TELEMETRY=0`,
  `OMB_DAILY_CHECKIN=0`, `OMB_OFF_THE_GRID=1`).
- Dynamic imports adiados para `vega`, `imapflow`/`nodemailer`, `undici`
  (`scripts/bundle-server.mjs`).
- `fleet` nativo (`server/fleet.ts`, 29.823 bytes): multi-tenant sem Docker
  por tenant — 1 usuário/serviço/portas/dados por cliente, com isolamento por
  nftables (ver `openmausbot-notas.md` § 5, opção B).
- O servidor **não** carrega Electron, testes, docs ou `node_modules` na
  imagem final.

---

## 4. Otimizações priorizadas — sem remover funcionalidade

Legenda de status: **ESTIMATIVA** = chute sem medir (nenhum teste de carga
rodou no upstream); **DOCUMENTADO** = número do próprio projeto nos docs;
**MEDIDO** = medido por mim, no protótipo Go (não no upstream). Nada foi
testado em produção; todo ganho abaixo precisa do teste indicado antes de
ser afirmado.

| # | Otimização | Arquivo(s) / motivo | Ganho esperado | Risco | Status |
|---|---|---|---|---|---|
| 0 | **Medir antes de tudo**: subir 1 instância, medir RSS/heap/tempo de boot/tempo de 1º pareamento, com 0/1/5 bots, com e sem navegador | — | — (base p/ todo o resto) | Baixo | TESTE A FAZER |
| 1 | **Chrome opcional por tenant**: tirar Chrome/`agent-browser` da imagem base; baixar/instalar na 1ª vez que um bot navegar, ou imagem `server-slim` + sidecar `browser` | `Dockerfile` (estágio `runtime`, `AGENT_BROWSER_VERSION=0.45.0` + libs gráficas); `server/browser-engine-release.ts` | Imagem bem menor (o Chrome + libs é a maior camada); boot igual; 1º uso de navegador mais lento (download 1x) | Médio — o 1º browse falha se o download falhar; precisa de cache no volume | ESTIMATIVA |
| 2 | **Caddy compartilhado por host**: 1 Caddy (ou 1 Go gateway, § 5) roteando N tenants por host/subdomínio, em vez de 1 Caddy por tenant | `compose.yaml`, `deploy/docker-compose.yml` (serviço `caddy` por tenant) | −1 processo + volumes por tenant; menos RAM parada por tenant | Baixo-Médio — configuração central vira ponto único; erro de roteamento afeta N tenants | ESTIMATIVA |
| 3 | **Heap e GC afinados por plano**: `NODE_OPTIONS=--max-old-space-size` por plano (ex.: free menor, pro maior) + manter o heap por cgroup (`server-launcher.ts` já faz) | `server/server-launcher.ts` (`heapSizeArgs`, `box-memory.ts`), `Dockerfile` (`NODE_OPTIONS=--max-old-space-size=6144` é só build) | Menos OOM em tenant pequeno; menos RAM reservada parada | Baixo — só muda teto, não comportamento | ESTIMATIVA |
| 4 | **Keep-alive do engine configurável por tenant**: os 10 min atuais viram variável (ex.: 2 min no free, 10 min no pro) | docs/self-hosting.md ("An engine stays loaded for ten minutes…"); `server/engine-*` | Menos RAM parada quando há muitos bots ociosos | Baixo — 1º turno após idle fica mais lento (cold start do CLI) | ESTIMATIVA |
| 5 | **Telemetria/check-in/logs no mínimo por padrão no SaaS**: `OMB_TELEMETRY=0`, `OMB_DAILY_CHECKIN=0`, rotação/limite p/ NDJSON e decision log | `server/daily-checkin.ts`, `server/decision-log.ts`, `server/privacy.ts`, `.env` do compose | Menos CPU/rede/disco por tenant; menos ruído | Baixo — perde contagem de uso anônima; nada de funcional | ESTIMATIVA |
| 6 | **Lazy-load de rotas pesadas**: converter os imports estáticos de `index.ts` em dynamic imports por grupo (bots, mídia, voz, cloud) — carregar o módulo só no 1º uso | `server/index.ts` (imports L0-260 + `dispatchRoutes` L26604); `server/routes/` (~150 módulos) | Boot mais rápido; menos memória no boot | Médio — risco de 1º acesso lento e de quebrar import circular; precisa de teste de fumaça por grupo | ESTIMATIVA |
| 7 | **Quebrar `server/index.ts` em módulos** (só reorganização, zero mudança de comportamento): extrair o gate, o feed SSE e os grupos de `if`s p/ arquivos | `server/index.ts` (1.175.263 bytes / 31.604 linhas) | Boot/compile cache menores; permite o item 6; manutenção | Médio — refactor grande, mas mecânico; coberto pelos testes existentes (há `.test.ts`/`.e2e.test.ts` p/ quase tudo) | ESTIMATIVA |
| 8 | **Static com cache e compressão**: servir `dist/` com `Cache-Control: immutable` p/ assets com hash + gzip/brotli pré-comprimido | `server/index.ts` L26317 (`serveStatic`); `server/harness/tunnel-gzip.ts` (gzip já existe p/ túnel) | Menos bytes por page load; menos CPU por request | Baixo | ESTIMATIVA |
| 9 | **Limitar workers no boot**: confirmar quais workers sobem no boot e adiar os adiáveis (ex.: `doctor-quick-check`, `lending-memory`) | `scripts/bundle-server.mjs` (entry points de workers); `server/doctor/`, `server/lending-memory.ts` | Menos threads/RAM no boot | Médio — **a verificar** quais sobem no boot; não afirmado aqui | TESTE A FAZER |
| 10 | **Teto de navegadores por plano**: `OMB_BROWSER_MAX_RUNNING` menor no free (ex.: 1) | `server/browser/*`, env `OMB_BROWSER_MAX_RUNNING` | Evita o pior caso (navegador = 400 MB/165 procs) no plano barato | Baixo — só limita concorrência, não remove | ESTIMATIVA |
| 11 | **Imagem `slim` sem skills embutidas**: `skills/` (copiada p/ `/app/skills` no `Dockerfile`) vira download sob demanda ou volume | `Dockerfile` (`COPY --from=build /src/skills ./skills`); `server/skill-library.ts` | Imagem menor | Baixo-Médio — skills offline deixam de existir se o download falhar | ESTIMATIVA |
| 12 | **SQLite/DuckDB afinados**: WAL + checkpoint periódico, `PRAGMA` de cache por tamanho do tenant | `server/data/`, `server/data-dir.ts`, `docs/runtime-contract.md` (`runtime.db`) | Menos I/O e menos picos de RAM em `messages.db` grande | Baixo-Médio — precisa medir antes/depois | TESTE A FAZER |

Ordem sugerida: **0 → 5 → 3 → 2 → 4 → 10 → 8 → 1 → 11 → 9 → 6 → 7**.
Os itens 0, 5, 3, 2, 4, 10 e 8 são configuração/ambiente — dá para fazer sem
tocar no código do upstream e sem risco de regressão funcional. Os itens 1,
11, 9, 6 e 7 mexem em build/código e pedem o teste de fumaça (subir, parear,
mandar 1 mensagem, abrir 1 navegador) antes de ir para o próximo.

---

## 5. Dá para migrar o Gateway para Go?

### 5.1 Veredito curto

- **Reescrever o Gateway inteiro em Go: não, não neste projeto.** É meses de
  trabalho com alto risco de quebrar comportamento, e o Gateway não é só HTTP
  — é o harness inteiro.
- **Go como camada separada na frente do Node (strangler fig): sim, viável,
  e é o desenho recomendado.** É exatamente o que o protótipo em
  `gateway-go-prototipo/` prova. E há precedente interno: o Relay já tem
  versão em Rust convivendo com a versão Node (`relay/Dockerfile.rust`,
  `load/compare.ts`).

### 5.2 O que o Gateway faz hoje (para dimensionar a migração)

Ver § 1. Em uma frase: HTTP + SSE + pareamento/auth + webhooks + roteamento
de mensagens + spawn e protocolo de engines (Claude/Codex/Grok) + bancos
(SQLite/DuckDB) + integrações (Composio, Boat, e-mail, voz, TTS) + desktop
remoto/navegador + backup/restore + fleet. A superfície HTTP sozinha são
~150 módulos de rota (`server/routes/`, 298 arquivos) atrás de um
`server/index.ts` de 31.604 linhas.

### 5.3 O que seria fácil de migrar (camada de borda, sem estado)

| Item | Por que é fácil | Compatibilidade a manter |
|---|---|---|
| `GET /api/health` | 1 linha, sem auth | Corpo exato `{"app":"openmausbot"}` (L26531-26533) |
| `GET /api/brand` | Só repassar | Corpo do `loadBrand()` (não verificado — repassar, não reimplementar) |
| Estáticos (`dist/`) | Servir arquivo | Mesmos paths, `Cache-Control`, gzip |
| `GET /api/events` (SSE) | Repassar o stream byte a byte | Headers SSE, `hello` + `Last-Event-ID`/`?since=` + replay (ficam no Node) |
| Receptor de webhooks (`/hooks/...`, porta 8800) | Validar segredo + enfileirar | Formato `wh_…`, Bearer, respostas 200/202, sem expor a API geral |
| Bot API (`POST /hooks/api/bots/<id>/messages`) | Validar key + repassar | Status 200/202/400/401/403/404/409/413/415/429/502 e limites (docs/bot-api.md) |
| Rate limiting / logs de acesso / métricas | Stateless no edge | Não mudar status codes nem corpos |
| Roteamento por tenant (host → upstream) | Tabela host→`127.0.0.1:porta` | `OMB_PUBLIC_URL`, `OMB_TUNNEL_SOCKET`/`OMB_WEBHOOK_SOCKET` |
| TLS na borda | Go tem TLS nativo; ou manter o Caddy | Certificados, `X-Forwarded-For`/`Proto`, `OMB_HTTPS_HOST` |

### 5.4 O que seria médio (dá, com cuidado)

| Item | Dificuldade |
|---|---|
| Pareamento mint/redeem (`POST/GET/DELETE /api/auth/pairing`, `/pair`) | Precisa do mesmo store de códigos (uso único + expiração + revogação) e do mesmo formato de link. O protótipo já faz isto em memória; em produção o store tem que sobreviver a restart (hoje vive no processo Node + dados) e respeitar que **só o dono pode mintar**. |
| `/api/auth/*` (sessões, stream-ticket, logout, member-code, extension-login, e-mail code) | Sessões com cookie + expiração + revogação por dispositivo; PKCE na extensão; códigos por e-mail com SMTP. Reimplementar é replicar regras de segurança — erro aqui é breach, não bug. |
| `/.well-known/openmausbot/environment` + domain-check | O descritor carrega o id do ambiente; o `serve --public-url` valida a resposta. Precisa byte-compatível. |
| `/api/sync/changes` + long-poll de telefones | Semântica de "o que mudou desde X" + reconexão; fácil de quebrar sync de celular. |

### 5.5 O que seria arriscado (não migrar; deixar no Node)

| Item | Por que é arriscado |
|---|---|
| `server/index.ts` + `server/routes/` (~150 módulos) | 31.604 linhas + ~150 módulos: bots, threads, cards/aprovações, computadores, voz, mídia, rotinas, triggers, compartilhamento, fleet, admin. Reescrever é reimplementar o produto. |
| `server/harness/registry.ts` + `bus.ts` | Lifecycle de engines, fan-in de eventos, replay do SSE com narrowing por viewer. Concorrência sutil; bug aqui perde mensagem ou vaza dado entre membros. |
| `server/drivers/` (Claude/Codex/Grok/ACP) | Protocolos nativos (stream-JSON, JSON-RPC, ACP), subprocessos, stdin/stdout, timeouts, recovery. Go é bom nisto, mas cada driver é um mundo. |
| Bancos (SQLite via `node:sqlite` + DuckDB nativo) | O Go teria que abrir os **mesmos arquivos** (`registry.db`, `messages.db`, `runtime.db`) com a mesma semântica transacional — ou os dois lados escrevem e corrompe. |
| `bot-box` (bubblewrap) + navegador (Chrome/CDP) + Cua Driver | Sandbox por namespace, Chrome DevTools Protocol, driver nativo — tudo amarrado a Linux/Node. |
| Composio / Boat / e-mail / TTS / voz | SDKs e fluxos OAuth de terceiros; reescrever é refazer integração por integração. |
| Backup/restore, `doctor`, `fleet` | Operações com estado e root; erro aqui perde dado de cliente. |

### 5.6 Prós e contras de um Gateway em Go (camada separada)

**Prós**
- Binário estático pequeno (~9 MB medido no protótipo) e RSS em idle ~7 MB
  (medido) vs ~1 GB do servidor Node parado (documentado pelo upstream).
  A borda deixa de custar 1 Caddy + acordar o Node para health/pareamento.
- Startup em milissegundos; sem runtime, sem `node_modules`, sem GC tuning.
- Concorrência explícita (goroutines) para proxy/SSE/rate limiting — bom
  para o caso "N tenants, muito idle".
- Precedente interno validado: o Relay já tem versão Rust lado a lado com a
  Node, com harness de comparação (`relay/load/compare.ts`).
- Migração incremental (strangler fig): cada endpoint pode mudar de lado
  quando estiver pronto, com rollback imediato (voltar o proxy para o Node).

**Contras**
- **Dois runtimes para operar** (Go + Node) em vez de um; mais uma peça para
  monitorar, logar e atualizar.
- O ganho real por tenant é pequeno se o Node continuar rodando atrás para
  tudo: a borda leve não emagrece o harness. O ganho grande (Chrome
  opcional, heap por plano, Caddy compartilhado) não depende de Go.
- Risco de divergência de contrato: qualquer diferença de status/header/corpo
  entre Go e Node quebra app desktop, celular ou webhook. Precisa de testes
  de contrato contínuos (ver § 6.3).
- Time precisa manter Go além de TypeScript; o upstream não vai manter esse
  gateway — é código nosso, fora do fork, que precisa acompanhar as mudanças
  do upstream (novo endpoint = novo proxy ou novo handler).

**Quando vale a pena**: quando o custo por tenant parado (Caddy + Node acordado
para health/pareamento) e a latência de borda forem o gargalo — ou seja, com
muitos tenants pequenos. **Quando não vale**: com poucos tenants grandes, onde
o custo dominante é o engine/navegador por bot — aí os itens do § 4 valem
mais.

---

## 6. Plano da migração Go como camada separada (desenho pronto)

### 6.1 Arquitetura-alvo (nada é reescrito; tudo é precedido)

```
                          ┌────────────────────────────┐
Internet / app / celular  │  Go Gateway (por host)     │
  ───────────────────────▶│  :8080 (ou :80/:443 + TLS) │
                          │  - /api/health (local)     │
                          │  - /pair + /api/auth/pairing│
                          │    (local, store persistido)│
                          │  - /api/events (proxy SSE)  │
                          │  - /hooks/* (valida + proxy)│
                          │  - resto → proxy p/ Node    │
                          └────────────┬───────────────┘
                                       │ 127.0.0.1:8799 (por tenant)
                          ┌────────────▼───────────────┐
                          │  Harness Node (inalterado) │
                          │  server/index.ts + routes  │
                          │  + drivers + SQLite/DuckDB │
                          └────────────────────────────┘
```

- **1 gateway Go por host** (não por tenant), roteando por host
  (`<tenant>.dominio` → upstream `127.0.0.1:<porta-do-tenant>`) ou por path.
  O Caddy por tenant sai (item 2 do § 4) — ou fica, com o Go atrás dele; a
  decisão é operacional, não de código.
- **O Node continua sendo o servidor**: dono dos dados, das sessões, dos
  engines e de todas as rotas. O Go nunca escreve em `registry.db` /
  `messages.db`.
- **Store de pareamento**: na fase 1, em memória no Go (como o protótipo)
  com TTL; na fase 2, persistido (SQLite próprio do gateway ou delegando o
  mint ao Node via `POST /api/auth/pairing` interno — preferir **delegar ao
  Node** até que o store Go prove ser confiável, para não duplicar a fonte
  de verdade dos códigos).
- **Compatibilidade obrigatória** (checklist): link `/pair#code=…`; código de
  uso único + expiração; `{"app":"openmausbot"}` no health; SSE `hello` +
  `Last-Event-ID`/`?since=` + replay; `/.well-known/openmausbot/environment`;
  `/hooks/wh_…` e Bot API com os mesmos status/limites; `X-Forwarded-For`/
  `Proto` e `Host` preservados; `OMB_*` (portas, URLs, sockets, licença);
  healthcheck do Docker continuando verde; `openmausbot pair` do CLI
  continuando a funcionar (ele fala com o Node direto, não com o gateway).

### 6.2 Fases (cada fase termina com o teste de fumaça verde)

- **Fase 0 — Medição (antes de qualquer código)**: subir 1 tenant Node puro;
  medir boot, RSS parado, RSS com 1 bot, latência de `/api/health` e de
  pareamento. Congelar os números como baseline. (TESTE A FAZER)
- **Fase 1 — Gateway como proxy puro** (o protótipo já é isto, menos o
  roteamento por host): Go na frente, tudo repassado, só `/api/health` local.
  Critério: `go test ./...` + fumaça (subir, parear, 1 mensagem) verde.
  Rollback: apontar o DNS/Caddy direto ao Node.
- **Fase 2 — Pareamento no Go**: mint/redeem/list/cancel no gateway, com
  store em memória + TTL (o protótipo já implementa); validar contra o
  comportamento do Node (código de uso único, expiração, link). Depois,
  decidir entre manter o store no Go (persistido) ou delegar o mint ao Node.
- **Fase 3 — SSE e webhooks no Go**: SSE como passthrough com
  `Last-Event-ID` preservado; `/hooks/*` com validação de segredo no gateway
  e repasse; Bot API com rate limiting no gateway (10/min por chave, igual
  ao upstream) antes de repassar.
- **Fase 4 — Endpoints sem estado, um por vez**: `/api/brand`, estáticos com
  cache, `/.well-known/*` (repassar, não reimplementar, até prova de
  byte-igualdade). Cada endpoint: teste de contrato + teste diferencial (ver
  § 6.3) antes de virar a chave; flag para voltar ao Node por endpoint.
- **Fase 5 — (só se valer) Auth no Go**: sessões/cookies/PKCE. É a fase de
  maior risco e só entra se as fases 1–4 provarem ganho real. Se não provar,
  parar na fase 4 — o desenho continua válido e útil.

### 6.3 Testes que provariam que nada quebrou

1. **Testes de contrato** (já existem no protótipo, ampliar): health exato,
   pareamento uso único/expiração/cancelamento, formato do link, SSE hello,
   proxy com headers preservados, 502 quando o upstream cai.
2. **Testes diferenciais (o mais importante)**: mesma requisição gravada vai
   para o Node puro e para o Node atrás do Go; status, headers (exceto
   `Date`) e corpo têm que ser idênticos. Rodar sobre a lista de endpoints
   públicos + Bot API + webhooks. Qualquer diff bloqueia a fase.
3. **Teste de fumaça fim a fim**: subir tenant, `pair`, abrir o link no
   navegador, criar 1 bot, mandar 1 mensagem, receber a resposta pelo SSE,
   abrir 1 navegador (se o plano permitir), pausar/retomar o container.
4. **Teste de carga leve**: N tenants idle atrás de 1 gateway; medir RSS do
   gateway, latência p95 de `/api/health` e de 1 pareamento, e confirmar que
   o Node parado não é acordado por health.
5. **Teste de queda**: matar o upstream → 502 JSON (não hang); matar o
   gateway → o Node continua íntegro e o rollback (DNS/Caddy direto) funciona.
6. **Teste de segurança**: código de pareamento de outro tenant não abre
   sessão neste; header `Authorization` alheio não vaza; loopback trust não
   é burlável via `X-Forwarded-For` forjado (o gateway é quem assina os
   headers que o Node confia — nunca aceitar `X-Forwarded-For` de fora).
7. **Teste de atualização do upstream**: após cada `git pull` do fork, rodar
   1–5 de novo (a Action de sync do PLANO já prevê fumaça; incluir o gateway
   nela).

### 6.4 Protótipo (entregue junto com esta análise)

`gateway-go-prototipo/` (Go 1.25, **zero dependências**, só stdlib):

- `main.go` — wiring, graceful shutdown.
- `gateway.go` — `GET /api/health` (contrato exato), pareamento (mint/list/
  cancel/redeem, uso único + TTL), `GET /pair`, `GET /api/events` (proxy do
  stream ou hello de demonstração), reverse proxy geral.
- `gateway_test.go` — 8 testes (`httptest`, sem rede externa).
- `README.md` — o que prova, o que não prova, como rodar, números medidos.

**Resultado real (medido nesta VM, Go 1.25.4, build estático
`CGO_ENABLED=0`)**: `go vet` limpo, `gofmt` limpo, **8/8 testes passando**
(~0,04 s), binário de **~8,9 MB**, **RSS ~7 MB em idle**, `GET /api/health`
devolvendo `{"app":"openmausbot"}` e pareamento mintando link no formato
`http://localhost:8080/pair#code=XXXX-XXXX`. O Go foi instalado na VM
durante o teste (ver `TESTE.md` § Ambiente); ele **não está mais presente
nesta VM** (verificado na auditoria de 2026-12-10: `/usr/local/go` ausente,
`go` fora do PATH) — para rodar o protótipo de novo, instale o Go 1.25+
antes. O código-fonte do protótipo está no workspace e é o artefato que fica.

---

## 7. Resumo executivo

- **"Gateway" não é um componente com esse nome no repo.** Nesta análise, é
  a camada servidora por tenant: harness Node (`server/index.ts`, 1,17 MB /
  31.604 linhas, ~150 módulos de rota) + Caddy + pareamento + relay + webhooks.
- **O que pesa**: o monolito `index.ts` e os ~150 módulos de rota (tudo
  carregado no boot); Chrome + libs gráficas na imagem (só usados quando o
  bot navega); engines (um processo por bot, ~700 MB trabalhando, keep-alive
  de 10 min); 1 Caddy por tenant; bundle com DuckDB nativo, Cua, vega, PDF,
  e-mail; build exigindo ~6 GB de heap.
- **O que já é leve**: `node:http` sem framework, bundle sem `node_modules`,
  testes/docs/Electron fora da imagem, cache de compilação, sockets Unix,
  `tini`, telemetria desligável, Relay com versão Rust, `fleet` nativo.
- **Otimizar sem cortar**: medir primeiro; depois configuração (telemetria,
  heap por plano, keep-alive do engine, teto de navegadores, Caddy
  compartilhado) e só então código (Chrome opcional, lazy-load de rotas,
  quebrar o `index.ts`). Nada de remover funcionalidade em nenhum item.
- **Go**: reescrever o Gateway inteiro é **inviável** no curto prazo (meses,
  alto risco — o Gateway é o harness inteiro). **Go como camada separada na
  frente do Node é viável** e é o desenho recomendado (strangler fig, com
  precedente no Relay em Rust). O protótipo prova o conceito: health exato,
  pareamento de uso único + expiração, SSE passthrough, proxy transparente —
  8/8 testes, binário ~9 MB, RSS ~7 MB em idle.
- **Próximo passo**: fase 0 (medir 1 tenant Node puro) e fase 1 (gateway como
  proxy puro com `/api/health` local), com os testes diferenciais do § 6.3
  como portão de cada fase.
