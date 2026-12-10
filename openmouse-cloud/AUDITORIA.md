# Auditoria da documentação — OpenMausBot Cloud

Data: 2026-12-10. Auditor: subagente de auditoria de documentação.

## Método

Lidos na íntegra: `PLANO.md`, `TESTE.md`, `leveza-openmausbot.md`,
`openmausbot-notas.md`, `orchestrator/README.md`,
`~/workspace/hermes-saas/entendimento.md`, mais `orchestrator/main.go` e
`orchestrator/panel.html` para conferir endpoints, nomes, fluxos e limites.
Verificações em disco: tamanho atual do `panel.html`, `go.mod` dos dois
módulos Go, contagem de testes do protótipo, presença do Go na VM e
ocorrências de "Open Mouse".

Regras cumpridas: nenhuma senha/chave foi escrita em arquivo ou neste
relatório; não foi tentado Docker nem SSH; não houve push; `main.go` e
`panel.html` não foram editados.

---

## Achados corrigidos

### F1 — Nome do produto errado: "Open Mouse" em vez de "OpenMausBot"
- **Onde:** `PLANO.md:1` (título) e `:8` ("Produto: Open Mouse Cloud");
  `TESTE.md:1` (título); `orchestrator/README.md:1` (título) e `:3`;
  `openmausbot-notas.md:191` ("plano do Open Mouse Cloud").
- **Correção:** trocado para "OpenMausBot Cloud" em todos esses pontos.
  Conferido depois com `grep`: zero ocorrências de "Open Mouse" restantes
  nos `*.md`.
- **Pendente:** `main.go` linhas 1 e 914 ainda dizem "Open Mouse Cloud"
  (comentário e log) — é código, fora do escopo desta tarefa (ver P1).

### F2 — PLANO dizia "imagem/fork OpenMausBot", mas o orquestrador usa a imagem do upstream
- **Onde:** `PLANO.md`, item 1 da construção.
- **Problema:** o orquestrador usa `ghcr.io/milind-soni/openmausbot:stable`
  (imagem oficial do upstream). O fork `rafacpti23/openmausbot` não publica
  imagem própria, então hoje **nada do fork** é usado pelo orquestrador.
- **Correção:** texto ajustado para deixar isso explícito.

### F3 — Mapeamento de LLM por tenant apresentado como parte da construção, mas não implementado
- **Onde:** `PLANO.md`, item 1 ("sub-key OmniRoute / budget LLM → o que o
  OpenMausBot precisar (login do engine ou chave de API do workspace, por
  tenant)").
- **Problema:** `main.go` só passa `OMB_LAN`, `OMB_PUBLIC_URL` e
  `OMB_SERVER_NAME` ao container. Não há injeção de login de engine nem de
  chave de API por tenant.
- **Correção:** marcado como "a definir, não implementado".

### F4 — DELETE descrito como "com confirmação"
- **Onde:** `PLANO.md`, lista de endpoints.
- **Problema:** a confirmação existe só no painel (diálogo `confirm` do
  `panel.html`); a API `DELETE /v1/instances/{id}` remove container +
  volume direto, sem confirmação.
- **Correção:** "a confirmação é no painel; a API remove direto".

### F5 — GET /usage descrito de forma vaga
- **Onde:** `PLANO.md` ("uso, se o OpenMausBot expuser").
- **Problema:** o comportamento atual já é conhecido — `main.go`
  (`handleUsage`) retorna `usage: null` com nota, porque o OpenMausBot não
  expõe uso por API.
- **Correção:** descrito o comportamento real.

### F6 — Painel descrito como "dashboard simples, igual ao demo do Hermes SaaS"
- **Onde:** `PLANO.md`, seção do painel administrativo.
- **Problema:** contradizia a seção "Decisões novas" logo abaixo (painel
  caprichado, já construído com busca/filtro e pareamento visível).
- **Correção:** texto atualizado para refletir o painel como construído.

### F7 — Endpoints descritos só como "com master key"
- **Onde:** `PLANO.md`, lista de endpoints.
- **Problema:** omitia que o painel usa a mesma API com cookie de sessão
  (`main.go`, `authed()` aceita Bearer **ou** sessão).
- **Correção:** "com master key Bearer — o painel usa a mesma API com cookie
  de sessão".

### F8 — Sincronização do fork escrita como plano em execução, sem status
- **Onde:** `PLANO.md`, seção "Fork leve + atualização automática".
- **Problema:** a GitHub Action de sync não existe e a perfilagem real do
  fork (passo 0) não foi feita — a análise em `leveza-openmausbot.md` foi
  só leitura de código.
- **Correção:** adicionado status "não iniciado" (Action) e "parcialmente
  feito" (perfilagem) em cada item.

### F9 — PR #1 do hermes_saas não mencionado no PLANO
- **Onde:** `PLANO.md`, "O que fica para depois".
- **Problema:** o contrato HTTP de mensagens por bot com idempotência para
  o OpenMausBot (PR #1, descrito em `entendimento.md` § 6) não foi incluído
  no orquestrador novo e não havia nenhuma referência a ele no plano.
- **Correção:** adicionado item pendente de avaliação. Decisão continua
  pendente (ver P7).

### F10 — Validade do código de pareamento dada como "não verificada" (desatualizado)
- **Onde:** `openmausbot-notas.md` § 5 e seção "Não foi encontrado".
- **Problema:** na época da exploração o prazo não tinha sido verificado,
  mas depois foi confirmado (docs.openmausbot.com): código de **uso único,
  válido por 10 min** (ex.: `RR8Y-BLR6-H939`). O `panel.html` já dizia
  "expira em 10 min" — os documentos se contradiziam.
- **Correção:** § 5 atualizado para o valor confirmado; na seção "Não foi
  encontrado" o item virou nota de "Resolvido depois da exploração".

### F11 — Atraso do fork sem aviso de que envelhece rápido
- **Onde:** `openmausbot-notas.md` § 4 ("2 commits atrás do upstream").
- **Problema:** é uma foto de 2026-12-10 ~02:00 -03; o upstream recebe
  vários commits por dia, então o número já pode estar errado.
- **Correção:** adicionado aviso "(foto dessa data — conferir de novo antes
  de usar)".

### F12 — Expiração do código de pareamento sem prazo na análise de leveza
- **Onde:** `leveza-openmausbot.md` § 1.2 ("O código é de uso único e tem
  expiração").
- **Correção:** adicionado "10 min, segundo docs.openmausbot.com; ex.:
  `RR8Y-BLR6-H939`".

### F13 — "Go instalado só para o protótipo (baixado em /tmp, efêmero)" contradiz o resto
- **Onde:** `leveza-openmausbot.md` § 6.4.
- **Problema:** `TESTE.md` diz que o Go 1.23.4 foi instalado na VM e o
  README aponta `/usr/local/go`; não foi um download efêmero em `/tmp`
  só para o protótipo.
- **Correção:** texto alinhado com o `TESTE.md`, com o acréscimo de que o
  Go **não está mais presente nesta VM** (verificado nesta auditoria:
  `/usr/local/go` ausente, `go` fora do PATH).

### F14 — Instrução de rodar aponta para um Go que não existe mais na VM
- **Onde:** `orchestrator/README.md` ("Go 1.23+ (nesta VM: /usr/local/go)")
  e `TESTE.md` § 7 (mesmo `export PATH`).
- **Problema:** `/usr/local/go/bin` não existe; `which go` não retorna nada.
  Quem seguir o README hoje trava no primeiro passo.
- **Correção:** README ajustado para "ajuste para onde o Go estiver
  instalado; Go 1.23+". No `TESTE.md` (registro datado) foi adicionada uma
  nota de auditoria no topo, sem reescrever o log.

### F15 — "Custo por instância (medido na documentação do OpenMausBot)"
- **Onde:** `orchestrator/README.md`, última seção.
- **Problema:** redação contraditória — é **documentado** pelo projeto
  OpenMausBot, não medido aqui.
- **Correção:** "Custo por instância (documentado pelo projeto OpenMausBot
  — não medido aqui)".

### F16 — Regra de validação do tenant incompleta
- **Onde:** `orchestrator/README.md`, "Como funciona por dentro" passo 1
  ("valida tenant (só `a-z0-9-`)").
- **Problema:** a regra real no código é `^[a-z0-9][a-z0-9-]{2,40}$` — 3 a
  41 caracteres, começando por letra ou número.
- **Correção:** regra exata escrita no README.

### F17 — Passo do `docker run` incompleto no README
- **Onde:** `orchestrator/README.md`, passo 3.
- **Problema:** omitia `--init`, `--shm-size 512m`, `--restart
  unless-stopped` e o bind da porta só em `127.0.0.1`, todos presentes no
  `main.go`.
- **Correção:** flags acrescentadas.

### F18 — QR do painel depende de serviço externo, sem documentar
- **Onde:** `orchestrator/README.md` (ausência).
- **Problema:** o `panel.html` gera o QR via `api.qrserver.com` — o QR só
  carrega com internet no navegador. Nada na documentação dizia isso.
- **Correção:** nota adicionada ao README.

### F19 — TESTE.md: título com nome errado + números que envelheceram
- **Onde:** `TESTE.md:1` e § 2/§ 4.
- **Correção:** título corrigido para "OpenMausBot Cloud". Adicionada nota
  de auditoria no topo: o painel hoje tem **13.493 bytes** (era 12.037 no
  teste, antes da edição com logo/QR/código) e o Go não está mais instalado
  na VM. Os números do log foram **preservados** — é um registro datado do
  momento do teste, não foi reescrito.

---

## Verificado e correto (não precisou de correção)

- **V1 — Endpoints:** a lista do PLANO/README confere com `main.go`
  (rotas, métodos, auth Bearer/sessão, 503 sem Docker, 401 sem auth, 400
  para tenant/plano inválido).
- **V2 — Variáveis de ambiente:** a tabela do README confere com
  `loadConfig()` (todos os defaults, incluindo `HOST_PORT_START=9100`,
  `OPENMOUSE_CONTAINER_PORT=8799`, `PUBLIC_URL_TEMPLATE`).
- **V3 — Fluxos:** criar/pausar/retomar/remover conferem com o código
  (`docker pause`/`unpause`/`rm -f` + `volume rm`; porta a partir de 9100;
  espera do health ~2 min; pareamento via `docker exec … openmausbot pair`).
- **V4 — Docker:** nenhum documento afirma validação com container real.
  Todos dizem, com honestidade, que containers não sobem nesta VM e que o
  teste real precisa da VPS.
- **V5 — Pareamento:** formato `…/pair#code=…`, código único de 10 min,
  QR e sessão de 30 dias consistentes entre `panel.html`, `leveza-*` e
  `notas.md` (após F10/F12).
- **V6 — Preços/números sem fonte:** nenhum preço inventado nos docs do
  OpenMausBot Cloud (preço/billing marcados como "a definir"). Os preços
  R$ 49/199 só existem no `entendimento.md` do Hermes — outro produto.
- **V7 — Protótipo Go:** `gateway_test.go` tem exatamente 8 funções de
  teste (confere "8/8"); `go.mod` do protótipo diz `go 1.25` e o do
  orquestrador `go 1.26.0`.
- **V8 — "12 otimizações":** o número no `TESTE.md` § 5 está certo — são
  os itens 1–12 da tabela de `leveza-openmausbot.md`; o item 0 é medição,
  não otimização.
- **V9 — `entendimento.md`:** snapshot datado de 2026-12-10 do
  `hermes_saas`; nenhum erro encontrado no escopo desta auditoria. Não
  editado — é registro histórico da leitura daquele repo.
- **V10 — Segredos:** nenhum valor real de senha/chave encontrado nos
  documentos auditados. O `ADMIN_PASSWORD` do `orchestrator/.env.example`
  é placeholder/default (verificado sem expor o valor).
- **V11 — Instagram:** nada sobre unfollow do Instagram nos documentos —
  fora de escopo, como instruído.
- **V12 — Nomes de infra:** a pasta `openmouse-cloud/` e o prefixo de
  variável `OPENMOUSE_*` são nomes de código/infra, não o nome do produto;
  mantidos como estão.

---

## Pendente (com motivo)

- **P1 — "Open Mouse" em `main.go` (linhas 1 e 914).** Comentário e log do
  orquestrador ainda usam o nome antigo. Motivo: é código — outros agentes
  estão mexendo nele; esta tarefa só cobre documentação.
- **P2 — Re-verificar "8/8 testes" do protótipo Go e o build do
  orquestrador.** Motivo: o Go não está instalado nesta VM nesta auditoria
  (ver F13/F14); é preciso reinstalar o Go 1.25+ para rodar `go test` e
  `go build` de novo.
- **P3 — Validação com container OpenMausBot real.** Motivo: Docker não
  sobe containers nesta VM (syscalls de init bloqueadas); precisa da VPS,
  e o SSH de saída está desligado — depende do Rafa habilitar.
- **P4 — Números datados do `TESTE.md` (binário de 14 MB, toolchain
  1.26.12).** Motivo: não são re-verificáveis retroativamente; mantidos
  como registro do momento do teste.
- **P5 — Snapshot do fork em `openmausbot-notas.md` § 4** (2 commits atrás,
  versão 0.1.200 vs 0.1.201, stars/forks/issues). Motivo: foto de
  2026-12-10; o upstream é muito ativo — re-checar antes de usar.
- **P6 — GitHub Action de sync do fork + perfilagem real (passo 0).**
  Motivo: não iniciados; a perfilagem depende de P3 (container real).
- **P7 — PR #1 do `hermes_saas` (contrato bot-messages com idempotência).**
  Motivo: sem decisão do Rafa sobre usar ou não no orquestrador novo.
- **P8 — LLM por tenant (login do engine / chave de API do workspace).**
  Motivo: não implementado (ver F3); decisão de desenho pendente.
- **P9 — Imagem do fork.** Motivo: o orquestrador usa a imagem oficial do
  upstream; publicar uma imagem do fork (se for o caso) é decisão pendente.
- **P10 — Limites da edição open-source sem licença, conteúdo de
  `enterprise/server/`, preço do Boat.** Motivo: seguem não verificados —
  estão listados na seção "Não foi encontrado" de `openmausbot-notas.md`.

---

## Arquivos corrigidos

- `PLANO.md` (F1, F2, F3, F4, F5, F6, F7, F8, F9)
- `TESTE.md` (F1, F19 — só título + nota de auditoria; log preservado)
- `leveza-openmausbot.md` (F12, F13)
- `openmausbot-notas.md` (F1, F10, F11)
- `orchestrator/README.md` (F1, F14, F15, F16, F17, F18)

Não editados: `orchestrator/main.go`, `orchestrator/panel.html` (código/painel,
fora do escopo), `~/workspace/hermes-saas/entendimento.md` (registro
histórico datado, sem erro encontrado no escopo).
