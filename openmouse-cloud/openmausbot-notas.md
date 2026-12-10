# OpenMausBot — notas de exploração do fork (só leitura)

Data da exploração: 2026-12-10. Fonte: GitHub via conector (conta `rafacpti23`), ferramentas de leitura apenas. Nada foi alterado no repo.
Fork: **rafacpti23/openmausbot** · Upstream: **milind-soni/OpenMausBot** · HEAD do fork verificado: `3d05444ccdc2` (2026-12-09 17:04 UTC).

---

## 1. O que é o app

- App de chat (estilo Telegram) onde cada contato da barra lateral é um bot/agente real — Claude ou Codex rodando por baixo — cada um com personalidade, modelo, computador próprio (cloud ou local) e apps conectados. Alternativa open-source ao Grok Bot (xAI), Meta Muse, OpenAI dots e Cue by Manus. Licença Apache 2.0 (exceto a pasta `enterprise/`, que tem licença própria source-available).
- Site: openmausbot.com. Também conhecido como MausBot; antes se chamava OpenGrokBot.
- **É primariamente um app desktop (Electron)**, com builds para macOS (Apple silicon e Intel, .dmg assinado), Windows (x64, .exe) e Ubuntu 24.04 (x64, .deb / AppImage beta; Fedora .rpm é community-supported).
- Arquitetura em dois processos: o app (React 19 + Tailwind, Vite) fala por HTTP + um stream SSE com um **harness server** que é dono de todos os processos de agente e normaliza cada provider num único fluxo de eventos. O app não tem transportes próprios.
- Motores (engines) dos bots: CLIs `claude` e `codex` instalados na máquina do usuário (login/assinatura existentes, sem proxy no meio), ou Grok Build (SDK que vem junto com o app). Dá para apontar qualquer engine compatível com ACP ou endpoint OpenAI-compatible via configuração (Settings → Engines; docs/custom-engines.md).
- Computador de cada bot: desktop Linux na nuvem via Boat (boat.dev, pago após trial), VM local isolada, ou — com opt-in explícito — o próprio computador do usuário (macOS e Ubuntu Xorg; Wayland desabilitado).
- Apps conectados: marketplace sobre Composio Sessions (Gmail, Slack, GitHub, Notion e centenas de outros), OAuth uma vez.
- Também existe: servidor MCP (stdio) para clientes externos, CLI headless (`openmausbot team apply`, `openmausbot run ...`), triggers (agendamentos e webhooks), voz (ElevenLabs, Fish Audio, Grok/xAI, vozes do Mac, Chatterbox local) e apps de celular (iOS/Android) que pareiam com o servidor.

### Como roda (resumo)

| Modo | Comando | Observação |
|---|---|---|
| Desktop (build pronto) | baixar .dmg/.exe/.deb da release | Harness embutido, nada de servidor separado |
| Do código-fonte | `pnpm install` → `pnpm dev:server` + `pnpm dev` (+ `pnpm dev:desktop`) | Node 24+, pnpm 10.33 |
| Via npm | `npm install -g openmausbot` → `openmausbot` | Primeira execução é um onboarding guiado (setas): escolhe acesso à IA, login ou chave de API, modelo, opcionalmente conecta o celular |
| Servidor (VPS / always-on) | `npx openmausbot serve` | Ver § "Pareamento" |
| Docker | `docker compose up -d` | Ver § 2 |
| Serviço do sistema | `npx openmausbot service install --public-url https://...` | Escreve unidade systemd (Linux) ou launchd (macOS) |

### Portas (confirmado)

| Porta / endereço | O quê |
|---|---|
| `127.0.0.1:8799` | Harness server (padrão; `OMB_PORT`) |
| `127.0.0.1:8800` | Receptor de webhooks, só `/health` e `/hooks/...` (padrão = `OMB_PORT` + 1; `OMB_WEBHOOK_PORT`) |
| `127.0.0.1:5199` | App web em dev (`pnpm dev`) |
| `8080` | Porta HTTP pública do stack Docker local (Caddy; `OMB_HTTP_PORT`, bind padrão `127.0.0.1`) |
| `80` / `443` | Stack Docker com domínio próprio (Caddy, TLS automático via Let's Encrypt) |
| `8080` | Imagem `cloud-home` (Fly) expõe 8080 |

- O servidor **só escuta em loopback** por padrão. Nunca se deve encaminhar a porta 8799 diretamente. O acesso externo é feito por uma das "ways in" (`--public-url`, `--domain`, `--tailscale`, `--lan`, `--tunnel`) ou pelo Caddy via sockets Unix.
- `npx openmausbot serve` aceita: `--public-url URL` (HTTPS próprio na frente), `--domain NOME` (o servidor baixa um Caddy pinado, escreve o Caddyfile e obtém certificado Let's Encrypt; precisa das portas 80/443), `--tailscale` (usa `tailscale serve`), `--lan` (escuta em todos os IPv4 mas recusa conexões cuja ponta não seja endereço privado), `--tunnel` (após `npx openmausbot account login`, dá um endereço web gratuito *.mausbot — "free MausBot web address").
- No Docker, o servidor fala com o Caddy por **dois sockets Unix** num volume tmpfs compartilhado (`OMB_TUNNEL_SOCKET=/run/openmausbot/http.sock`, `OMB_WEBHOOK_SOCKET=/run/openmausbot/hooks.sock`); o servidor nunca binda nada além de loopback dentro do container.

### Pareamento — como funciona e onde aparece

Sim, existe **URL/link de pareamento**. O fluxo confirmado:

1. No servidor, roda-se o comando de pareamento. Ele **imprime um código, um link e um QR**:
   - Docker local: `docker compose exec omb openmausbot pair` → link `http://localhost:8080/pair#code=…` (ou `http://192.168.1.20:8080/pair#code=…` em LAN).
   - Docker com domínio: `docker compose exec omb openmausbot pair` → link `https://<DOMÍNIO>/pair#code=…`.
   - npx/serve: `npx openmausbot serve ...` **imprime um único link de pareamento** na saída; `npx openmausbot pair` gera um código quando o servidor roda como serviço (o log do serviço nunca mostra o código).
2. O usuário cola esse link no app desktop em **＋ → Connect to a server** (o README diz "Connect to a server"; o docs/self-hosting.md diz "＋ → Connect to another computer" / "Connect to another computer"). Também dá para abrir o link no navegador e parear por lá.
3. Detalhes do mecanismo (lidos nos docs/commits): cada cópia do app tem um installation ID (`mbx_…`, não é segredo); o pareamento pode ser por código digitado, página one-click com PKCE (`/pair/extension`), código por e-mail, ou sign-in da conta. Sessões podem ser encerradas removendo o dispositivo em Devices. Há ainda login por e-mail (`OMB_SIGNIN_EMAILS`, `OMB_SIGNIN_MEMBER_EMAILS`) como alternativa ao código.
4. Celular: o primeiro `openmausbot` pergunta sobre conectar o telefone (opcional, default pular). O QR é um app link (Android) ou web link (iOS aceita os dois). Um telefone **não pode usar link localhost**. Com `OMB_PHONE_RELAY=1` (após `openmausbot login --relay`), o pareamento por QR passa pelo MausBot Relay.
5. O desktop também pode instalar o servidor num VPS via SSH sozinho (Settings → Devices → Add a device → Your own server): instala Node 24 + pacote npm em `~/.openmausbot-server`, serviço systemd user / LaunchAgent, e abre túnel `ssh -N -L` — nesse caminho **não precisa de código de pareamento** (o app cria o código pelo túnel e se pareia sozinho).

### Dados / persistência

- Desktop: tudo em `~/.openmausbot` (transcripts, chaves, eventos; logs NDJSON por thread). `config.json` com modo `0600` no Unix; no servidor, chaves de API vindas do `setup` ficam em **plaintext** em `config.json` (no app desktop empacotado as chaves passam pelo keychain do SO, mas `config.json` ainda guarda em plaintext chaves OpenCode, chaves dadas a um engine e valores de header MCP).
- Servidor Docker: `HOME=/data` dentro do container; **tudo persiste no volume `/data`** (`/data/.openmausbot` = estado do app; logins dos engines `~/.claude`, `~/.codex` etc. também ficam no volume). O banco de conversas é `registry.db` (+ `messages.db`); há um `openmausbot doctor --data` para reparar.
- Servidor via desktop/SSH: dados em `~/.openmausbot-server/data` na máquina remota.
- Webhooks: receptor dedicado em `127.0.0.1:8800` (ou `OMB_PORT`+1); segredo do webhook é mostrado uma vez na criação/rotação; recomenda-se `Authorization: Bearer <segredo>`; para entrega pública, proxyar só esse receptor (ex.: Tailscale Funnel).

---

## 2. Docker — imagem oficial, Dockerfile, compose

### Imagem oficial: SIM, existe

- **`ghcr.io/milind-soni/openmausbot:latest`** — publicada pelo CI a cada push em `main`. Cada release também é tagueada `v…`, e a tag **`stable`** é a versão que os próprios Clouds do projeto rodaram por 48h (o `deploy/update.sh` fixa a `stable` por digest no `.env`).
- Imagem multi-arquitetura (amd64 e arm64; `docker buildx --platform linux/arm64` — Raspberry Pi 4/5, servidores ARM; em arm64 usa Chromium do Debian em vez de Chrome for Testing, que não tem build ARM64).
- O `Dockerfile` (raiz, 18.788 bytes) tem 3 estágios: `build` (Node 24, pnpm 10.33, `pnpm build:server` + `vite build`), `runtime` (Node 24 bookworm-slim + Chrome for Testing via `agent-browser` 0.45.0 + libs do Chrome, git, curl, tini) e dois targets finais:
  - **`server`** (default do `docker build .`): servidor self-hosted. Roda como usuário não-privilegiado `maus`, `HOME=/data`, `OMB_SERVER_IMAGE=1`, entrypoint `tini -s`, CMD `node dist-server/server-launcher.js` (launcher que reinicia o servidor quando ele pede, sem derrubar o container).
  - **`cloud-home`** (`docker build --target cloud-home`): imagem "OMB Cloud Pro home machine" — inclui Caddy + cloudflared embutidos, Python/pdftotext/unzip, bubblewrap, socat, TigerVNC (Xvnc), ffmpeg, uv/uvx, pnpm; roda como root no início e entrega segredos ao servidor por pipe; expõe 8080; CMD `node /app/dist-server/cloud-home-start.js`. É a imagem do produto Cloud do autor, não a do self-host comum.
- Build precisa de ~6 GB de memória (README/docs: em servidor menor, adicionar swap ou usar a imagem publicada). O build instala Chrome for Testing "last-known-good Stable" e os engine CLIs passados em build-arg.
- Não há `docker-compose.yml` na raiz com esse nome; há **`compose.yaml`** (raiz) e **`deploy/docker-compose.yml`**.

### `compose.yaml` (raiz — Docker local / home network)

Serviços: `omb` + `caddy` (imagem `caddy:2`).

- `omb`: build a partir de `./deploy/local`, args `BASE_IMAGE` (default `ghcr.io/milind-soni/openmausbot:latest`) e `ENGINES` (default `@anthropic-ai/claude-code @openai/codex`); imagem final `openmausbot-local:latest`; `init: true`, `shm_size: 512m`, `restart: unless-stopped`; volumes `data:/data` e `edge:/run/openmausbot` (tmpfs, sockets); healthcheck `curl -sf http://127.0.0.1:8799/api/health | grep -q openmausbot`.
- `caddy`: portas `${OMB_BIND_ADDRESS:-127.0.0.1}:${OMB_HTTP_PORT:-8080}:80`; volumes `./deploy/local/Caddyfile`, `edge`, `caddy_data`, `caddy_config`.
- Uso: `docker compose up -d --build` → `http://localhost:8080`; `docker compose exec omb openmausbot pair` para o link. Para LAN: `OMB_BIND_ADDRESS=0.0.0.0 OMB_PUBLIC_URL=http://192.168.1.20:8080 docker compose up -d` (só atrás do roteador; em IP público responderia HTTP puro para a internet inteira).

### `deploy/docker-compose.yml` (VPS com domínio próprio — "One OpenMausBot tenant")

O próprio comentário do arquivo diz: **"One OpenMausBot tenant: the harness server plus Caddy for TLS + login."**

- `omb`: imagem `${OMB_IMAGE:-ghcr.io/milind-soni/openmausbot:latest}` (ou build do contexto `..` com `ENGINES`); `init: true`, `shm_size: 512m`; volumes `data:/data`, `edge:/run/openmausbot`; healthcheck igual ao de cima.
- `caddy`: `caddy:2`, portas `80:80` e `443:443`; volumes `./Caddyfile`, `edge`, `caddy_data`, `caddy_config`.
- Instalador de um comando (Ubuntu 22.04/24.04 x86-64, dados em `/opt/openmausbot`, script `deploy/install.sh`, 55 KB): `curl -fsSL https://raw.githubusercontent.com/milind-soni/OpenMausBot/main/deploy/install.sh | sudo sh -s -- --domain maus.example.com` → depois `cd /opt/openmausbot && sudo docker compose exec omb openmausbot pair`. `sudo /opt/openmausbot/update.sh` atualiza (com cópia dos dados antes; `./update.sh` fixa a versão `stable` por digest). `--uninstall` para e mantém os dados.
- Há também `deploy/local/` (setup local), `deploy/podman/` (receita Podman rootless full-stack) e `deploy/fly/` (Cloud home no Fly.io).

### Variáveis de ambiente (confirmadas nos arquivos lidos)

| Variável | Onde / para quê | Default |
|---|---|---|
| `OMB_PORT` | Porta do harness server | `8799` |
| `OMB_WEBHOOK_PORT` | Porta do receptor de webhooks | `8800` |
| `OMB_DATA_DIR` | Pasta de dados do servidor | `/data/.openmausbot` (na imagem) |
| `OMB_PUBLIC_URL` | URL pública usada nos links de pareamento | `http://localhost:${OMB_HTTP_PORT:-8080}` (compose local); `https://${DOMAIN}` (deploy) |
| `OMB_WEBHOOK_PUBLIC_URL` | Base das URLs de webhook (`https://<DOMÍNIO>/hooks/wh_…`) | herda `OMB_PUBLIC_URL` |
| `OMB_SERVER_NAME` | Nome que o app desktop mostra para o servidor | `mausbot-docker` (local); `${DOMAIN}` (deploy) |
| `OMB_TUNNEL_SOCKET` / `OMB_WEBHOOK_SOCKET` | Sockets Unix servidor↔Caddy | `/run/openmausbot/http.sock` / `hooks.sock` |
| `OMB_LICENSE_KEY` | Licença (também aceita `license.key` na pasta de dados; a mais recente vence; graça de 14 dias) | vazio |
| `OMB_SIGNIN_EMAILS` / `OMB_SIGNIN_MEMBER_EMAILS` | Quem pode entrar com código por e-mail (admins / membros chat+aprovações) | vazio (gerido em Settings → Remote access) |
| `OMB_SIGNIN_SMTP_URL` / `OMB_SIGNIN_SMTP_FROM` | SMTP próprio para os códigos por e-mail | vazio |
| `OMB_PHONE_RELAY` | `1` = pareamento de celular por QR via MausBot Relay | vazio |
| `OMB_LAN` | `1` = servidor escuta em todos os IPv4 (só responde a endereços privados) | — |
| `OMB_OFF_THE_GRID` | `1` = não envia nada sobre uso (Settings → Privacy) | off |
| `OMB_TELEMETRY` / `DO_NOT_TRACK` | `0`/`1` desliga telemetria anônima | on |
| `OMB_DAILY_CHECKIN` | `0` desliga o check-in diário anônimo | on |
| `OMB_BOT_BOX` | Sandbox dos bots (`required` no compose.box.yaml) | — |
| `OMB_BROWSER_MAX_RUNNING` | Nº máximo de navegadores simultâneos | auto (≤40% do limite de processos/memória) |
| `OMB_EXTENSION_IDS` | IDs de extensão Chrome confiáveis (MausBot) | — |
| `OMB_ANTHROPIC_API_KEY` | Chave Anthropic do workspace (o `ANTHROPIC_API_KEY` do ambiente é **deliberadamente ignorado** pelo servidor) | — |
| `OMB_SERVER_IMAGE` | `1` = este container é um servidor (a imagem já define) | `1` |
| `OMB_CLI_PREFIX` | Prefixo dos comandos impressos pela CLI dentro do container | `docker compose exec omb openmausbot` |
| `ENGINES` | Pacotes npm de engine CLIs a embutir no build da imagem | `@anthropic-ai/claude-code @openai/codex` (compose local); vazio (deploy — a imagem publicada não traz nenhum) |
| `OMB_BASE_IMAGE` / `OMB_LOCAL_IMAGE` / `OMB_IMAGE` | Imagem base / imagem local / imagem a rodar | `ghcr.io/milind-soni/openmausbot:latest` / `openmausbot-local:latest` |
| `OMB_BIND_ADDRESS` / `OMB_HTTP_PORT` | Bind e porta HTTP do Caddy local | `127.0.0.1` / `8080` |
| `OMB_HTTPS_HOST` / `OMB_TRUSTED_PROXY_CIDRS` | Host HTTPS p/ Tailscale Serve e CIDRs dos proxies confiáveis | vazio |
| `DOMAIN` | Domínio público (deploy) — Caddy emite o certificado | `maus.example.com` (exemplo) |
| `COMPOSE_PROJECT_NAME` / `OMB_DATA_VOLUME` / `OMB_DATA_EXTERNAL` | Nome do projeto compose / nome do volume de dados / reutilizar volume existente | `openmausbot` / `<projeto>_data` / `false` |
| `CADDY_IMAGE` | Imagem do Caddy | `caddy:2` |

Variáveis de build da imagem: `ENGINES`, `CLOUD_HOME_ENGINES`, `AGENT_BROWSER_VERSION` (0.45.0), `CHROME_CACHE_TAG`, `CHROMIUM_CACHE_TAG`, `UV_VERSION` (0.13.4, cloud-home).

### Volumes (confirmado)

- `data` → `/data`: **toda a persistência** (estado `~/.openmausbot`, logins dos engines, conversas, `license.key`). É o que se faz backup. No deploy com domínio, o volume é o `data` do compose (em `/opt/openmausbot/data` no instalador).
- `edge` (tmpfs, 1 MB, `mode=1777`) → `/run/openmausbot`: só os dois sockets; recriado a cada start, fora de `/data` (que os sandboxes dos bots enxergam).
- `caddy_data` / `caddy_config`: dados do Caddy (certificados etc.).

### Healthcheck

`curl -sf http://127.0.0.1:8799/api/health | grep -q openmausbot` (30s intervalo, 5s timeout; no compose local `start_period: 30s, retries: 5`; no deploy `retries: 3`; na cloud-home, `http://127.0.0.1:8080/api/health`).

---

## 3. Estrutura do repo

- **Linguagem principal: TypeScript** (confirmado no GitHub e no `package.json`). UI em React 19 + Vite + Tailwind 4; desktop em Electron 43; servidor em TypeScript/Node 24 (arquivos `.ts` com `--experimental-strip-types` em dev; build com `tsc` + bundle).
- **`package.json`**: nome `openmausbot`, versão **0.1.200** (no fork; o upstream já está em 0.1.201 — ver § 4), `private: true`, `engines.node >= 24`, `packageManager pnpm@10.33.0`. Scripts principais: `dev` (vite), `dev:server`, `dev:desktop`, `build`, `typecheck`, `test` (vitest + broker + electron + packaged-server), `package:mac|win|linux`.
- **Pastas da raiz** (listagem completa lida): `.claude`, `.github`, `.oss-scanner`, `.well-known`, `announcements`, `apps` (docs), `build`, `cloudflare` (control-plane + composio-broker, Cloudflare Workers), `companion`, `connector`, `deploy`, `docs`, `electron`, `enterprise`, `evals`, `packages` (só `phone-protocol`), `public`, `scripts`, `server`, `shared`, `skills`, `src`, `third_party` (cua-driver), mais `Dockerfile`, `compose.yaml`, `electron-builder.yml`, `pnpm-workspace.yaml`, `pnpm-lock.yaml` (408 KB).
- **`server/`** — o peso principal do backend: centenas de arquivos `.ts` (muitos com 20–100 KB; ex.: `config.ts` 69 KB, `composio.ts` 51 KB, `browser-runtime.ts` 56 KB, `engine-standalone.ts` 45 KB, `cli.ts` 60 KB, `cloud-home.ts` 73 KB de teste) + uma quantidade enorme de arquivos `.test.ts` / `.e2e.test.ts`. Subpastas: `drivers/`, `harness/`, `bot-box/`, `browser/`, `data/`, `doctor/`, `drivers`, `headless`, `hooks`, `host`, `email`, `decider`, etc. Destaque: `server/fleet.ts` (29,8 KB) + `fleet-cli.ts` (23 KB) + `fleet-agent.ts` — o multi-tenant nativo (ver § 5).
- **`electron/`** — shell desktop: centenas de arquivos `.mjs` + `.node-test.mjs`; `main.mjs` tem 209 KB, `preload.cjs` 62 KB, `cloud-account.mjs` 75 KB. É a segunda maior massa do repo.
- **`src/`** — app React: `App.tsx` (36 KB), `components/`, `state/`, `lib/`, `locales/`, `pair/`, `styles.css` (176 KB).
- **`docs/`** — documentação extensa (~60 arquivos .md; `self-hosting.md` 133 KB, `team-cloud.md` 125 KB, `cloud-pro.md` 199 KB, `deploy-vps.md` 49 KB, `composio.md` 36 KB). Há docs em pt-BR (`localization-pt-br.md`).
- **`enterprise/`** — `FEATURES`, `LICENSE` (própria), `README.md`, `scripts/`, `server/` (conteúdo não enumerado em detalhe).
- **O que pesa**: o código-fonte em si é grande (milhares de arquivos TS/JS, muitos testes e2e), mais o Electron e o navegador embutido. Não há `node_modules` commitado (`.gitignore` padrão; `pnpm-lock.yaml` tem 408 KB). Não há modelos de IA no repo (os modelos vêm dos CLIs/serviços externos). Assets: `docs/screenshots/`, `public/`, `third_party/cua-driver/` (runtime nativo Cua 0.63.3 verificado por hash). A imagem Docker pesa sobretudo pelo Chrome for Testing + libs gráficas + Node.
- **Tamanho total do repo**: não foi possível obter via as ferramentas MCP de leitura (a busca `user:rafacpti23 openmausbot` retornou 0 resultados e o `get_file_contents` não informa tamanho agregado). Indicadores: `pnpm-lock.yaml` 408 KB, README 36 KB, Dockerfile 18,8 KB, `docs/self-hosting.md` 133 KB; `server/` e `electron/` somam centenas de arquivos, vários acima de 50 KB. É um monorepo grande, não um projeto pequeno.

---

## 4. Upstream original e atraso do fork

- **Upstream: `milind-soni/OpenMausBot`** (criado 2026-08-11; 31.621 stars, 4.516 forks, 1.518 issues abertas em 2026-12-10; descrição: "Open-source Grok Bot alternative with a virtual machine that bots can use"; topics incluem `electron`, `docker`, `typescript`, `self-hosted`). O site é openmausbot.com e os downloads apontam para as releases do upstream.
- **Fork: `rafacpti23/openmausbot`** — HEAD `3d05444ccdc2` ("Composio: bots can no longer remove an app's connection (#9286)", Milind Soni, 2026-12-09 17:04 UTC).
- **Atraso: 2 commits atrás do upstream** em 2026-12-10 ~02:00 -03:
  - Upstream HEAD: `cc4c43608dd5` — "chore(release): bump version to 0.1.201 (#9311)", 2026-12-10 03:16 UTC.
  - Um commit antes: `6edbee7519b5` — "Skills: a Finder-style page for every bot's skills (#9297)", 2026-12-10 03:07 UTC.
  - Ou seja, o fork está no commit `3d05444`, que é o 3º commit mais recente do upstream.
- **Commits próprios do fork: nenhum encontrado.** Nos últimos 30 commits listados do fork, todos os autores são do upstream (Milind Soni 15, Omkar Satpute 4, Aditya Umale 2, etc.). O fork é, até onde foi verificado, um espelho puro do upstream naquele ponto — nenhuma modificação do Rafa.
- Consequência prática: dá para atualizar com `git fetch upstream && git merge upstream/main` (ou rebase) sem conflitos próprios; o risco é o volume de mudanças do upstream (projeto muito ativo — vários commits por dia).

---

## 5. SaaS multi-tenant: 1 instância por cliente

### Veredito: sim, 1 container por tenant é viável — e é o modelo que o próprio projeto documenta

O `deploy/docker-compose.yml` já se descreve como **"One OpenMausBot tenant"** (servidor + Caddy). E o projeto tem ainda um modo multi-tenant nativo sem Docker:

### Opção A — 1 container por tenant (Docker, modelo documentado)

Por tenant: **1 container `omb` (imagem `ghcr.io/milind-soni/openmausbot`) + 1 container Caddy** (ou um Caddy/reverse proxy compartilhado na frente, desde que aponte para o socket ou porta de cada tenant — o compose de referência usa 1 Caddy por tenant).

Por instância é preciso:
- **1 volume de dados** (`data:/data`) — estado, conversas, logins dos engines, `license.key`. Sem ele, tudo se perde no restart.
- **1 porta/host**: no compose de referência, Caddy publica 80/443 por tenant — ou seja, **1 domínio (ou subdomínio) por tenant** (`DOMAIN=<tenant>.exemplo.com`, TLS automático) ou, no compose local, 1 porta HTTP distinta por tenant (`OMB_HTTP_PORT` diferente, `OMB_PUBLIC_URL` apontando para ela). O servidor em si sempre escuta `127.0.0.1:8799` dentro do container; o acesso externo passa pelo Caddy/proxy.
- **Variáveis por tenant**: `DOMAIN` (ou `OMB_PUBLIC_URL` + `OMB_HTTP_PORT` + `OMB_BIND_ADDRESS`), `OMB_SERVER_NAME`, `OMB_LICENSE_KEY` (se houver licença), `OMB_SIGNIN_EMAILS` / `OMB_SIGNIN_MEMBER_EMAILS` (quem pode entrar), `OMB_PHONE_RELAY` se quiser pareamento de celular.
- **Chave de LLM por tenant**: não há "uma chave por container" obrigatória no Docker — o modelo de acesso à IA é por workspace e tem 3 formas (confirmado em docs/self-hosting.md, "Provider keys, billed per token" e "Signing the engines in without a terminal"):
  1. **Login pessoal dos engines** (Claude Code / Codex): cada engine é logada **dentro do container** (`docker compose exec omb claude`, ou via Settings → AI → Providers: Codex mostra um código one-time para a página de device da OpenAI; Claude abre a página de sign-in da Anthropic e devolve um código para colar). O login fica no volume `/data` e sobrevive a restarts/upgrades. É o caminho "assinatura do usuário", sem chave de API.
  2. **Chave de API do workspace** (cobrança por token): em Settings → AI → Other services — **Anthropic API key** (enquanto salva, todos os bots Claude rodam nela; `ANTHROPIC_API_KEY` do ambiente é ignorado; usar a página, `config.json` ou `OMB_ANTHROPIC_API_KEY`), **OpenAI-compatible key + base URL** (OpenRouter por default, ou Groq/Together/gateway/OpenAI), **xAI API key** (engine Grok API + geração de imagem). Codex não tem caminho de chave por design — sempre usa login pessoal ChatGPT.
  3. **Build-arg `ENGINES`** para embutir os CLIs na imagem (`@anthropic-ai/claude-code @openai/codex`); a imagem publicada **não traz nenhum engine** — eles são instalados/logados depois, via Settings.
- **Recursos por instância** (números do próprio projeto, docs/self-hosting.md "Running on a container platform"): servidor parado ~1 GB de RAM e ~20 processos/threads; cada bot trabalhando ~700 MB e ~45 processos (contar ~80 por bot trabalhando); cada navegador aberto ~400 MB e ~165 processos. Tabela de referência: 5 bots simultâneos → limite de 1.024 processos e 6 GB; 10 bots → 2.048 e 10 GB; 20 bots → 4.096 e 18 GB. O build da imagem precisa de ~6 GB de RAM. Ou seja: **1 container por tenant é pesado** (~1 GB parado + ~700 MB por bot ativo) — o custo por tenant é o ponto de atenção, não a viabilidade técnica.
- **Isolamento**: cada tenant tem seu próprio `/data`, seus próprios sockets, seu próprio Caddy; bots de um tenant não veem o outro. Atenção: dentro de um container, os bots rodam sob o usuário `maus` com sandbox bubblewrap (`OMB_BOT_BOX`); o modelo de confiança é "loopback = dono".
- **Pareamento por tenant**: o usuário final recebe **só a URL de pareamento** (`https://<domínio-do-tenant>/pair#code=…`), gerada por `docker compose exec omb openmausbot pair` (imprime código + link + QR). É exatamente o fluxo que o plano do Open Mouse Cloud previa ("usuário recebe apenas a URL de pareamento"). O link expira/é de uso único por código (não foi verificado prazo de validade — ver "Não encontrado").
- **Pausar/retomar/excluir por tenant**: `docker compose stop/start/rm` no stack do tenant (+ remover o volume para excluir de vez). O instalador tem `--uninstall` (para e mantém os dados).
- **Atualizar por tenant**: `git pull && ./update.sh` (fixa a `stable` por digest, com cópia dos dados e rollback se o novo não subir saudável) ou `docker compose pull omb && docker compose up -d`.

### Opção B — `openmausbot fleet` (multi-tenant nativo, sem Docker por tenant)

Descoberto em docs/self-hosting.md ("Many client workspaces on one server") e em `server/fleet.ts` / `fleet-cli.ts`:

- `openmausbot fleet init --domain example.com` (uma vez, como root, com wildcard DNS `*.example.com`) e depois por cliente:
  - `openmausbot fleet create acme --admin owner@acme.test --member @acme.test --brand ... --anthropic-key-file ... --cap 50 --memory 1G`
  - `openmausbot fleet users acme add bob@acme.test --chat-only`
  - `openmausbot fleet list` / `fleet suspend acme` (página 503, serviço parado; resume desfaz) / `fleet upgrade` / `fleet delete acme --yes` (`--keep-data` preserva a home)
- Cada workspace: **seu próprio usuário do SO, seu próprio serviço `openmausbot@<nome>`, suas próprias portas loopback, sua própria pasta de dados, marca, lista de sign-in e chave de provider**, acessível em `<nome>.<domínio>` via Caddy do sistema. Isolamento reforçado: home privada, `/tmp` privado, sem novos privilégios, sistema read-only e regra nftables que restringe as portas de cada workspace ao seu usuário, ao Caddy e ao root.
- O primeiro admin entra com código por e-mail. `OMB_LICENSE_KEY` é repassada a todos os workspaces. Há um "fleet agent" (serviço root num socket Unix) que expõe Settings → Installations no app (criar/suspender/resumir/excluir/atualizar, ver gasto do mês), com audit log em `/var/log/openmausbot/fleet.jsonl`.
- **Isto é, na prática, o "SaaS multi-tenant" já implementado pelo autor** — vale avaliar antes de construir um orquestrador próprio em cima de Docker. Atenção: o `fleet` exige root e Linux com systemd/nftables/Caddy no host (não é containerizado), e o recurso de gestão via UI depende da feature `admin` (enterprise).

### Pontos de atenção para o SaaS (confirmados)

- **A licença**: `OMB_LICENSE_KEY` / `license.key` existe e é lida pelo servidor (ganhou destaque nos docs; há "spend limits and sell prices (enterprise)" e pasta `enterprise/`). Não foi verificado se o uso sem licença limita nº de bots/workspaces — ver "Não encontrado".
- **Custo de LLM**: bots compartilham o login/assinatura do engine ou a chave do workspace; não há billing interno por token no open-source (o ledger de uso existe — "Claude Code reports the real cost per turn to the usage ledger" — mas a cobrança é externa).
- **O desktop não é necessário no servidor**: a imagem Docker roda só o servidor + UI web; o usuário final usa o navegador ou o app desktop para parear.
- **Telefone**: pareamento por QR via Relay precisa de `openmausbot login --relay` prévio no container.

---

## Não foi encontrado / não verificado (sem inventar)

- **Tamanho total do repo em MB**: não retornado pelas ferramentas MCP de leitura (a busca por `user:rafacpti23 openmausbot` retornou 0 itens; o `get_file_contents` não agrega tamanho).
- **Validade/expiração do código de pareamento** (`/pair#code=…`): não verificado — os docs dizem que o código é impresso e colado, mas não informam prazo nem se é de uso único (há menção a códigos com `renewal`/`fresh` no fluxo da extensão Chrome, não no `pair` comum).
- **Limites da edição open-source sem licença** (nº de bots, workspaces, recursos enterprise): mencionados como existentes, mas os limites exatos não foram lidos.
- **Conteúdo detalhado de `enterprise/server/`** e das regras de licenciamento por tenant: não enumerado (só a existência da pasta e da licença própria).
- **Preço/custo da imagem ou do Boat**: Boat é pago após trial (README), mas valores não foram consultados.
- **Teste real de subida**: nada foi executado — nenhuma imagem foi baixada, nenhum container subiu, nenhum `pair` foi gerado. Tudo acima é leitura de código/docs.
- **`deploy/local/README.md`** e **`docs/deploy-vps.md`** completos: não lidos na íntegra (só os trechos citados no self-hosting); podem ter detalhes extras de portas/variáveis.

---

## Resumo executivo (para o parent)

- **O que é**: app de chat Electron (TypeScript/React 19) + harness server Node 24; cada bot é um agente Claude/Codex/Grok com computador próprio; local-first, dados em `~/.openmausbot` (ou `/data/.openmausbot` no container).
- **Como sobe**: desktop por .dmg/.exe/.deb; do código com `pnpm dev:server` + `pnpm dev`; via npm `npx openmausbot` (onboarding guiado); servidor com `npx openmausbot serve --public-url|--domain|--tailscale|--lan|--tunnel`; Docker com `docker compose up -d` (raiz ou `deploy/`); VPS com instalador de um comando (`deploy/install.sh --domain`).
- **Portas**: harness `127.0.0.1:8799` (`OMB_PORT`); webhooks `127.0.0.1:8800` (`OMB_WEBHOOK_PORT`); app dev `127.0.0.1:5199`; Docker local: Caddy em `8080` (bind `127.0.0.1`); Docker com domínio: `80`/`443`. O servidor nunca escuta fora de loopback — o acesso externo é via Caddy (sockets Unix) ou uma das "ways in" do `serve`.
- **Variáveis principais**: `OMB_PORT`, `OMB_WEBHOOK_PORT`, `OMB_PUBLIC_URL`, `OMB_WEBHOOK_PUBLIC_URL`, `OMB_SERVER_NAME`, `OMB_LICENSE_KEY`, `OMB_SIGNIN_EMAILS`/`OMB_SIGNIN_MEMBER_EMAILS`, `OMB_SIGNIN_SMTP_URL`/`FROM`, `OMB_PHONE_RELAY`, `OMB_LAN`, `OMB_DATA_DIR`, `DOMAIN`, `OMB_HTTP_PORT`, `OMB_BIND_ADDRESS`, `ENGINES`, `OMB_IMAGE`, `OMB_ANTHROPIC_API_KEY`.
- **Pareamento**: `openmausbot pair` (ou `docker compose exec omb openmausbot pair`) imprime código + link + QR; o link é `https://<DOMÍNIO>/pair#code=…` (ou `http://localhost:8080/pair#code=…` local); o usuário cola no app desktop em **＋ → Connect to a server** (ou abre no navegador). É a "URL de pareamento" que o SaaS entregaria ao cliente.
- **Imagem Docker oficial: SIM** — `ghcr.io/milind-soni/openmausbot:latest` (CI a cada push em `main`; tags `v…` por release e `stable` = versão rodada 48h nos Clouds do autor). `Dockerfile` na raiz com targets `server` (default) e `cloud-home`; `compose.yaml` na raiz e `deploy/docker-compose.yml` (este último já rotulado "One OpenMausBot tenant").
- **Multi-tenant**: 1 container por tenant é viável e é o modelo documentado (1 volume `/data`, 1 domínio/subdomínio ou 1 porta HTTP por tenant, ~1 GB RAM parado + ~700 MB por bot ativo). Alternativa nativa: `openmausbot fleet` (um workspace por cliente no mesmo Linux, com usuário/serviço/portas/dados próprios e subdomínio por cliente) — merece avaliação antes de construir orquestrador próprio.
- **Fork**: `rafacpti23/openmausbot` é espelho puro do upstream `milind-soni/OpenMausBot`, **2 commits atrás** (HEAD `3d05444`, 2026-12-09; upstream em `cc4c436`, versão 0.1.201), **nenhum commit próprio** nos últimos 30 commits verificados.
