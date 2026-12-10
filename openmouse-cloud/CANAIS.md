# Canais WhatsApp e Telegram no OpenMausBot — pesquisa

Data: 2026-12-10. Só pesquisa e documentação — nenhum código foi alterado.

**Conclusão em uma frase:** o OpenMausBot **não tem canal nativo de WhatsApp nem de Telegram hoje**; "channels" dentro dele são salas/contextos internos do app, Telegram/iMessage estão como "coming soon" no produto Cloud pago do autor, WhatsApp nem aparece no roadmap público, e o único canal externo real (Slack) só existe no Cloud do autor, via um componente Admin que **não está no repositório open-source**. Para o SaaS, WhatsApp e Telegram teriam de ser construídos como uma ponte (bridge/relay) no orquestrador — desenho na seção 5.

---

## 1. O que foi verificado e como

| Fonte | O que foi lido | Quando/commit |
|---|---|---|
| docs.openmausbot.com (home) | Página inicial da documentação oficial — nenhuma seção de canais externos de mensagem | 2026-12-10 |
| docs.openmausbot.com/docs/features/automation | Rotinas e webhooks | 2026-12-10 |
| Busca `site:docs.openmausbot.com telegram whatsapp` | **Zero resultados** | 2026-12-10 |
| mausbot.com/pricing | Página de preços do autor (MausBot Cloud) | 2026-12-10 |
| Upstream `milind-soni/OpenMausBot`, commit `ad8f542` (main) | Árvore completa: **11.901 arquivos**; busca por nome de arquivo | 2026-12-10 |
| Upstream `server/routes/channels.ts` (795 linhas) | Lido na íntegra (início) + busca por telegram/whatsapp no arquivo | 2026-12-10 |
| Upstream `docs/team-slack.md` (151 linhas) | Lido na íntegra | 2026-12-10 |
| Upstream `docs/composio.md` | Lido + busca por telegram/whatsapp | 2026-12-10 |
| Upstream `docs/mcp-server.md` | Via busca (resumo + tabela de tools) | 2026-12-10 |
| Fork `rafacpti23/openmausbot` | Compare com upstream via API do GitHub | 2026-12-10 |
| Hermes SaaS `rafacpti23/hermes_saas` (main) | `app/api/channels.py`, `app/core/channels/telegram.py`, `app/core/channels/whatsapp.py` lidos na íntegra | 2026-12-10 |
| Orquestrador atual `~/workspace/openmouse-cloud/orchestrator/main.go` | Lido na íntegra | 2026-12-10 |

**Atenção ao falso cognato:** boa parte do que aparece na web sobre "OpenClaw channels" (Telegram via BotFather, WhatsApp via Baileys, `openclaw channels add`) é do **OpenClaw**, outro projeto. O OpenMausBot **não** é um fork do OpenClaw e **não** herdou esses canais. Não confundir.

---

## 2. Nativo no OpenMausBot (existe de fato)

### 2.1. "Channels" = salas/contextos internos, não mensageria externa

No OpenMausBot, *channel* é um agrupamento de bots dentro do app (ex.: Trabalho, Pessoal, um projeto), cada um com seu transcript, instruções, pasta de trabalho e roster de bots — é o equivalente a uma pasta/contexto, não a um conector de Telegram/WhatsApp.

Evidências:

- `server/routes/channels.ts` importa `GroupRecord`, `room threads`, `mentions`, `channel-queue` — é a API das salas de grupo. **Zero ocorrências de "telegram" ou "whatsapp" no arquivo.**
- Na árvore do repo (11.901 arquivos), **zero arquivos** com `telegram` ou `whatsapp` no nome; zero com `discord`, `imessage` ou `feishu`. Os únicos 8 arquivos com `channel` no nome são as rotas/fila de canais internos (`server/routes/channels.ts`, `server/channel-queue.ts`, `docs/verification/channels.md` etc.).
- O README descreve os channels como *"Keep Work, Personal, and each project in separate channels without cloning your bots"*.
- O servidor MCP expõe `list_channels`, `create_channel`, `send_channel_message` — tudo sobre esses canais internos.

### 2.2. Slack — existe, mas só no Cloud do autor (não reutilizável no SaaS)

`docs/team-slack.md` documenta a integração com Slack em detalhe — e ela **não** serve para o nosso caso:

- Quem fala com o Slack é o **Admin** (`openmaus-cloud`, o produto Cloud do autor). O Admin recebe os eventos do Slack, identifica o membro da equipe e repassa cada mensagem à Cloud daquele time **com uma sessão aberta para aquele membro** (pareamento assinado).
- O **token do bot do Slack nunca chega na máquina da Cloud** e a Cloud nunca fala com o Slack.
- Rotas na Cloud: `GET /api/slack/team/bots`, `POST /api/slack/team/messages` (com `id` de idempotência, `audience` `team`/`member`, `bot`, `conversationId`, `text`), `POST /api/slack/team/messages/<id>/stop`; e a Cloud reporta o andamento de volta ao Admin em `POST <Admin>/api/cloud/machines/slack` (status `running`/`waiting`/`completed`/`failed`/`stopped`).
- Limitações declaradas: sem foto, sem streaming parcial, sem arquivos, **aprovações e perguntas são respondidas no MausBot, nunca no Slack**; uma mensagem no Slack é uma linha nova, nunca responde um card.
- **Fora de Team Cloud / My Cloud, todas essas rotas respondem 404** — ou seja: no app desktop e num servidor self-hosted (o nosso caso, container Docker por tenant), o Slack não existe.
- O componente Admin (`openmaus-cloud`) **não está no repositório open-source**: busca por `openmaus-cloud` na árvore do upstream retornou zero arquivos. Ele é o produto hospedado do autor. Não dá para reutilizar — teria de ser recriado do zero.

A página de preços do autor confirma o status comercial: *"Your bots in Slack — A direct message with MausBot; no channels"* (ou seja, DM, não canais de equipe).

### 2.3. Apps de celular (iOS/Android) e pareamento

O usuário final acessa os bots pelo app desktop, pelo navegador ou pelos apps de celular pareados (`openmausbot pair`, código de uso único, 10 min). Isso é acesso ao próprio app, não um canal de WhatsApp/Telegram.

### 2.4. Motores/engines e computadores

Não têm relação com canais de mensagem: cada bot roda Claude/Codex/Grok etc. Nada ali recebe mensagem de fora.

---

## 3. Via integração (Composio / webhook / MCP) — o que existe e o que dá para aproveitar

Nada aqui é um canal de WhatsApp/Telegram pronto, mas são as peças que uma ponte usaria.

### 3.1. Composio — apps conectados (ferramentas de saída + gatilhos de entrada)

- Marketplace de 500+ apps (Gmail, Slack, GitHub, Notion, Linear...) via **Composio Sessions**: OAuth uma vez no workspace e todos os bots usam aqueles apps **como ferramentas** (ex.: o bot lê e envia e-mail, posta no Slack).
- **App events**: um evento num app conectado pode disparar um bot (automação `when: "app_event"`). O Composio envia o evento ao serviço gerenciado e o servidor coleta por long-poll. Limites: 500 eventos/dia no desktop, 2.000/dia no Cloud pago.
- **O que NÃO foi confirmado:** o `docs/composio.md` do upstream (36 KB) tem **zero menções a Telegram ou WhatsApp**. Não foi confirmado se os toolkits de Telegram/WhatsApp do catálogo Composio estão expostos no serviço gerenciado do OpenMausBot — nem como ferramenta de envio, nem como gatilho de entrada. Ou seja: "o bot mandar mensagem no Telegram via Composio" é uma hipótese **não confirmada**, e mesmo se existisse seria envio iniciado pelo bot, não um canal de atendimento bidirecional (alguém mandar mensagem no Telegram e o bot responder).
- Com a própria chave Composio (fora do serviço gerenciado), app events **não funcionam ainda** (`trigger_info` avisa isso).

### 3.2. Webhooks de entrada (receptor dedicado)

- O OpenMausBot sobe um receptor de webhooks em `127.0.0.1:8800` por padrão (`OMB_PORT` + 1; `OMB_WEBHOOK_PORT`). Ele expõe **só** `/health` e rotas secretas `/hooks/...` — nunca a API geral.
- Autenticação: `Authorization: Bearer <segredo>` (preferido) ou capability URL; o segredo é mostrado uma vez na criação/rotação.
- Uso documentado: gatilhos de automação ("quando um PR abrir, revise-o") — incluindo endpoint assinado para GitHub (`X-Hub-Signature-256`, `X-GitHub-Delivery`, `X-GitHub-Event`).
- **Relevância para canais:** o receptor prova que o servidor aceita eventos externos por HTTP com segredo por automação, mas ele dispara **automações** (tarefas), não injeta mensagens numa conversa de bot com resposta síncrona. Não é, por si só, um canal de chat.
- **Ponto de atenção para o SaaS:** o orquestrador atual só mapeia a porta do harness (8799 → porta do host). A porta 8800 do receptor **não é mapeada** por tenant hoje. Para webhooks externos chegarem a um tenant, seria preciso mapear 8800 por tenant **ou** centralizar no orquestrador (ver seção 5).

### 3.3. MCP server + API HTTP do harness (ponto de injeção de mensagens)

- O OpenMausBot inclui um servidor MCP **stdio** para clientes externos (Claude Desktop, Cursor etc.). Tools (ver `docs/mcp-server.md`):
  - Inspecionar: `get_system_health`, `list_bots`, `list_channels`, `get_bot_messages`, `get_channel_messages`, `search_messages`, `list_available_models`;
  - Criar/organizar: `create_bot`, `update_bot_profile`, `create_channel`, `update_channel`, `create_task`, `switch_task`, `rename_task`;
  - Executar: `send_bot_message`, `send_channel_message`, `wait_for_conversation`, `interrupt_conversation`, `set_bot_model`.
- `send_bot_message` / `send_channel_message` aceitam `send_id` opcional (idempotência: reenvio com o mesmo id devolve o recibo do primeiro envio). Por baixo, o MCP chama a API HTTP do harness: `POST /api/bots/:id/messages` (confirmado no doc e na descrição do PR #517).
- O MCP **não** expõe: aprovar requests, lembrar grants, deletar dados, importar times, mudar credenciais, nem controlar o ciclo de vida dos computadores.
- **Relevância para canais:** `POST /api/bots/:id/messages` (+ `wait_for_conversation` / leitura de mensagens) é o ponto de injeção que uma ponte Telegram/WhatsApp usaria para entregar a mensagem do usuário ao bot e buscar a resposta. É a peça central do desenho da seção 5.
- **Não confirmado:** o modelo de autenticação dessa API HTTP num servidor em container (no desktop, tools que enviam exigem sessão pareada / `OPENMAUSBOT_TOKEN`; no container, se o loopback é confiável por si só ou se exige token — ver seção 7).

### 3.4. Rotinas (schedules)

Agendamentos por bot (uma vez, intervalo de 5–1.440 min, dias da semana), com relatório no thread do bot. Útil para mensagens proativas, não para responder no WhatsApp/Telegram.

### 3.5. `openmausbot fleet` (multi-tenant nativo)

Existe e já é o "SaaS" do autor (workspaces por cliente no mesmo Linux), mas **nada nele fala de canais externos** — não muda o quadro de WhatsApp/Telegram.

---

## 4. O que ainda não existe / precisaria ser construído

| Canal | Status no OpenMausBot (verificado) | Fonte |
|---|---|---|
| **Telegram** | **Não existe.** Listado como "coming soon" nos planos Pro e Max do MausBot Cloud do autor | mausbot.com/pricing: *"Coming soon — Telegram and iMessage — On Pro and Max"*; *"Message your bots from Telegram and iMessage"* |
| **WhatsApp** | **Não existe. Nem aparece no roadmap público.** Nenhuma menção no site de preços, na documentação oficial (busca no site: zero resultados) ou no código (zero arquivos) | docs.openmausbot.com, mausbot.com/pricing, árvore do repo |
| **iMessage** | Não existe; "coming soon" junto com Telegram, nos planos pagos do Cloud do autor | mausbot.com/pricing |
| **Slack** | Existe, mas **só** no Cloud do autor (Team/My Cloud), via Admin separado que não é open-source; 404 no self-hosted | `docs/team-slack.md` |
| **Discord** | Não existe (zero arquivos no repo) | árvore do repo |

Observações importantes:

- O "coming soon" de Telegram é do **produto Cloud pago do autor** (Pro US$ 49/mês, Max US$ 99/mês). **Não foi confirmado** se, quando lançar, será open-source no repo ou exclusivo do Cloud dele. Apostar que virá para o self-hosted é especulação — não contar com isso no plano.
- O fork `rafacpti23/openmausbot` está **0 commits à frente e 3 atrás** do upstream (2026-12-10) e **não tem nenhum commit próprio** — ou seja, não há nada sobre canais no fork; tudo que vale aqui é o upstream.
- O Hermes SaaS tinha canais porque o **Hermes Agent** (Nous Research) já traz adaptadores nativos de Telegram/Discord/Slack e um provider de WhatsApp — ver seção 6. O OpenMausBot não traz nenhum adaptador equivalente. A troca de Hermes por OpenMausBot **perdeu** essa capacidade pronta; ela precisa ser reconstruída do lado do orquestrador.

---

## 5. Desenho: como cada instância do SaaS ganharia esses canais

Princípio: como o OpenMausBot não tem adaptador de canal, o canal vive **fora do container**, como um serviço de ponte (bridge/relay) — de preferência **no orquestrador** (um relay central multi-tenant) ou um micro-serviço por tenant. O container do tenant continua intacto; a ponte fala com ele pela API HTTP do harness (`POST /api/bots/:id/messages` + leitura/espera da resposta).

### 5.1. O que precisa de conta/token por tenant

| Canal | Credencial por tenant (o usuário final providencia) | Onde vive |
|---|---|---|
| **Telegram** | Token de bot do **@BotFather** (um bot por tenant; o usuário cria com `/newbot` e cola o token no painel). Opcional: segredo de webhook do Telegram para validar a origem das entregas | Nova tabela no SQLite do orquestrador (ex.: `channels`), com o token guardado — nunca em log nem devolvido na API |
| **WhatsApp — opção A (recomendada): Papi API** | Nada novo do usuário: reutiliza a sessão de WhatsApp que a Papi API já provê (mesmo modelo do Hermes SaaS). O tenant conecta escaneando o QR da sessão dele na Papi | `session_name` por tenant + webhook da Papi apontando para o orquestrador |
| **WhatsApp — opção B: Cloud API oficial (Meta)** | Conta WhatsApp Business + número + token de acesso (WABA). É o caminho oficial, sem risco de banimento por automação, mas exige cadastro Meta e aprovação de templates para mensagens fora da janela de 24h | Credenciais Meta por tenant no orquestrador |
| **WhatsApp — opção C: Baileys/Web (não oficial)** | Sessão pareada por QR no número do usuário (como WhatsApp Web). **Não recomendado como padrão**: é engenharia reversa do protocolo Web, fora dos termos do WhatsApp, com histórico de banimento de números por uso automatizado (risco documentado no ecossistema de bots open-source). Só considerar se o usuário aceitar o risco explicitamente | Arquivos de sessão por tenant (volume do relay) |

### 5.2. O que o orquestrador precisaria expor (novo — hoje não existe nada de canais)

Hoje o orquestrador só tem instâncias (`POST/GET /v1/instances`, pause/resume/delete, usage) e o painel. Não há nenhuma rota de canal. Proposta (nomes sugestivos, a definir na implementação):

| Endpoint | Função |
|---|---|
| `POST /v1/instances/{id}/channels` `{channel: "telegram" \| "whatsapp", credentials: {...}}` | Conectar um canal: valida a credencial (Telegram: `getMe` na Bot API, como o Hermes fazia), salva e ativa o relay |
| `GET /v1/instances/{id}/channels` | Listar canais conectados e status (o Hermes tinha esse endpoint como stub retornando `[]` — aqui ele precisa funcionar de verdade, lendo a tabela) |
| `DELETE /v1/instances/{id}/channels/{channel}` | Desconectar: revoga no relay, apaga a credencial |
| `GET /v1/instances/{id}/channels/whatsapp/qr` | Devolver o QR da sessão (opções A/C) para o painel exibir — mesmo padrão que o Hermes já tinha |
| `POST /hooks/channels/telegram/{instance_id}` | Webhook público do Telegram (um por instância, com segredo) — recebe o update e entrega ao relay |
| `POST /hooks/channels/whatsapp/{instance_id}` | Webhook da Papi API (opção A) ou da Meta (opção B) — recebe a mensagem e entrega ao relay |
| `GET /v1/instances/{id}/channels/{channel}/status` | Saúde do canal (conectado, aguardando QR, erro, último update) |

E no banco (SQLite): tabela `channels` (`instance_id`, `channel`, `status`, `credentials` cifradas, `external_id` — ex.: `bot_username` / `session_name`, `created_at`, `updated_at`) + tabela de idempotência (`update_id`/`message_id` já processados, para não responder duas vezes o mesmo update).

E no painel admin: seção "Canais" no card da instância — conectar Telegram (campo de token + botão validar), conectar WhatsApp (QR + status), desconectar, ver status. O usuário final receberia esses dados via API da Papi (mesmo fluxo do `access` de hoje).

### 5.3. Fluxo da ponte (relay), igual para os dois canais

```
Telegram / WhatsApp
   │  update / mensagem (webhook)
   ▼
Orquestrador — relay de canais (novo)
   │  1. valida origem/segredo do webhook
   │  2. idempotência: update já processado? ignora
   │  3. resolve tenant → instância → bot (qual bot responde: o "bot principal" do tenant, a definir)
   │  4. POST /api/bots/:id/messages no harness do tenant (porta já mapeada 127.0.0.1:host_port)
   │  5. aguarda a resposta (wait/polling das mensagens)
   │  6. envia a resposta de volta no canal (sendMessage / Papi API / Cloud API)
   ▼
Usuário no Telegram / WhatsApp
```

Decisões que o relay precisa tomar (e que não existem hoje):

- **Qual bot responde:** cada instância pode ter vários bots; o canal precisa de um bot padrão por tenant (sugestão: o primeiro bot, ou um bot "atendimento" criado no provisionamento) e, depois, de roteamento por comando/grupo.
- **Aprovações:** no Slack do autor, cards de aprovação/pergunta **não** são respondidos no canal — só no app. É plausível que o mesmo limite valha para qualquer ponte (o bot pode pedir aprovação e travar a resposta), mas isso **não foi confirmado** para a API HTTP — ver seção 7. O relay precisa de uma política: avisar o usuário no canal ("preciso de aprovação no app") ou deixar a resposta pendente.
- **Sessão/conversa:** mapear `chat_id` do Telegram / número do WhatsApp → thread do bot, para manter contexto por pessoa (o OpenMausBot já tem threads por bot; o relay precisa escolher/criar a thread certa por remetente).
- **Mídia/arquivos:** texto primeiro; foto/áudio/documento é fase 2 (o Slack do autor também não suporta arquivos na v1).
- **Grupos:** começar com DM/1:1; grupos exigem menção/política de acesso (no Slack do autor, `team` vs `member` são audiências diferentes com regras próprias).

### 5.4. O que o usuário final precisaria fazer

| Canal | Passo a passo do usuário final |
|---|---|
| **Telegram** | 1. Abrir `@BotFather` no Telegram → `/newbot` → nome e username → copiar o token. 2. No painel (ou na Papi), colar o token em "Conectar Telegram". 3. Abrir o bot no Telegram e mandar a primeira mensagem. Opcional: em grupos, adicionar o bot e configurar privacidade/menção |
| **WhatsApp (Papi API)** | 1. No painel, clicar "Conectar WhatsApp". 2. Escanear o QR com o celular (**Configurações → Aparelhos conectados → Conectar um aparelho**). 3. Aguardar status "conectado". Se a sessão cair, gerar novo QR |
| **WhatsApp (Cloud API)** | 1. Criar conta WhatsApp Business e registrar o número na Meta. 2. Gerar token de acesso e configurar o webhook da Meta apontando para o endpoint do orquestrador. 3. Aprovar templates se for mandar mensagem fora da janela de 24h |

### 5.5. Alternativas avaliadas (e por que não são o caminho)

| Alternativa | Veredito |
|---|---|
| Esperar o Telegram "coming soon" do autor | Incerto: pode ser exclusivo do Cloud pago dele; sem data pública. Não é plano |
| Usar o Slack do autor (`docs/team-slack.md`) | Inviável: exige o Admin `openmaus-cloud`, que não é open-source e não está no repo |
| Composio como canal | Não confirmado que Telegram/WhatsApp estejam no serviço gerenciado; e seria ferramenta de saída, não canal bidirecional |
| Webhook do OpenMausBot (`/hooks/...`) como canal | Dispara automações, não conversa com resposta; não substitui a ponte |
| Adaptar o código do Hermes (`TELEGRAM_BOT_TOKEN` no `.env`) | Não funciona: o OpenMausBot **não lê** essa variável — não há adaptador de Telegram no código dele. Jogar token no `.env` e reiniciar (como o Hermes fazia para Discord/Slack) não faria nada aqui |

---

## 6. O que o Hermes SaaS já tinha sobre canais (contraste)

Verificado lendo o código da `main` (`rafacpti23/hermes_saas`):

| Aspecto | Hermes SaaS | OpenMausBot Cloud (hoje) |
|---|---|---|
| Canais previstos | Telegram, WhatsApp, Discord, Slack (`ChannelType` no `models.py`; `POST /v1/instances/{id}/channels`) | Nenhum |
| Telegram | `connect_telegram`: valida o token via `GET api.telegram.org/bot<token>/getMe`, grava `TELEGRAM_BOT_TOKEN` no `.env` do container e reinicia. Funciona porque o **Hermes Agent lê essa variável nativamente** | Sem adaptador — o mesmo truque não faria nada |
| WhatsApp | `connect_whatsapp`: cria sessão na **Papi API** (`POST /api/v1/whatsapp/sessions`), devolve QR (`GET .../sessions/{id}/qr`), grava `WHATSAPP_PROVIDER=papi`, `WHATSAPP_SESSION_NAME`, `PAPI_API_URL`, `PAPI_API_KEY` no `.env` do container; `GET /whatsapp/qr` para o QR atual; disconnect apaga a sessão na Papi. **Depende 100% da Papi API** | Sem nada equivalente; o padrão da Papi API pode ser reutilizado pela ponte (opção A da seção 5.1) |
| Discord / Slack | Só gravam o token no `.env` (`DISCORD_BOT_TOKEN`, `SLACK_APP_TOKEN`/`SLACK_BOT_TOKEN`) e reiniciam — **sem validação** de que o agente leu as variáveis | Não aplicável |
| Listar canais | `GET /v1/instances/{id}/channels` retorna **sempre lista vazia** — comentário no código: *"MVP: retorna lista vazia. Próxima fase: ler de hermes_channels"* | Não existe endpoint |
| Registro | Canal salvo no Supabase (`hermes_channels`) via `logger.save_channel` | Não existe tabela |

Lição: no Hermes, o orquestrador era fino porque o **agente** fazia o trabalho pesado de canal. No OpenMausBot, o agente não faz — o trabalho pesado (receber update, injetar no bot, devolver resposta) cai no **orquestrador/relay**. O desenho da seção 5 já leva isso em conta; o que se reaproveita do Hermes é o **contrato da API de canais** (conectar/listar/desconectar/QR) e o **fluxo de WhatsApp via Papi API**, não a implementação interna.

Registro relacionado: o PR #1 do Hermes (não mergeado, `feat/bot-messages-contract`) desenhou um contrato HTTP idempotente para o OpenMausBot (`POST /hooks/api/bots/{bot_id}/messages`, `Idempotency-Key`, `409` em conflito) — é um precedente útil de como expor o bot por HTTP com idempotência, no mesmo espírito do que o relay precisaria.

---

## 7. Não confirmado / falta verificar (não inventar)

1. **Autenticação da API HTTP do harness num container** (`POST /api/bots/:id/messages`): no desktop, enviar exige sessão pareada/token; no servidor em container, não foi confirmado se o loopback basta ou se é preciso token — e como o orquestrador obteria esse token por tenant. **É o primeiro item a verificar antes de construir o relay.**
2. **Como aguardar a resposta do bot por HTTP**: o MCP tem `wait_for_conversation`; o equivalente HTTP direto (ou polling de `GET /api/bots/:id/messages`) não foi confirmado. Afeta o desenho do relay (síncrono vs. polling vs. SSE).
3. **Aprovações via API**: se um bot pede aprovação durante um turno iniciado pela API, o que acontece com a resposta — trava, falha, ou avisa? (No Slack do autor, cards só se resolvem no app.)
4. **Composio e Telegram/WhatsApp**: se os toolkits de Telegram/WhatsApp do catálogo Composio estão disponíveis no serviço gerenciado do OpenMausBot. Não consta na documentação dele.
5. **Telegram "coming soon"**: sem data e sem confirmação de que será open-source. Não contar com isso.
6. **WhatsApp**: nenhum sinal público de roadmap. Qualquer prazo seria chute.
7. **Qual bot responde por tenant** e como ficam threads por remetente: decisão de produto, não algo a "verificar" no upstream — precisa ser definida pelo Rafa antes da implementação.
8. **Webhook da Papi API para WhatsApp** (formato do payload de mensagem recebida, reentregas, expiração de sessão): era o desenho do Hermes, mas não foi verificado ao vivo — confirmar com a Papi antes de construir a opção A.
9. **Custos/limites**: mensagens do Telegram são gratuitas via Bot API; WhatsApp Cloud API cobra por conversa/template; Baileys não tem custo direto, mas tem risco de banimento. Valores exatos não foram consultados.

---

## 8. Recomendação de caminho (ordem sugerida)

1. **Verificar os itens 1–3 da seção 7** contra um container real (o orquestrador já sobe um: `POST /api/bots/:id/messages` + leitura da resposta). Sem isso, o relay é desenho no papel.
2. **Telegram primeiro**: é o canal mais simples — um token, Bot API pública e gratuita, sem QR, sem sessão que cai, sem risco de banimento. Um relay mínimo (webhook → injeta no bot → devolve resposta) valida toda a arquitetura.
3. **WhatsApp depois, via Papi API (opção A)**: reaproveita o fluxo que o Hermes já tinha (sessão + QR + webhook), sem depender da Meta nem de cliente não-oficial.
4. **Só então** avaliar Cloud API oficial (opção B) para clientes que precisam de número comercial, e descartar ou isolar Baileys (opção C) como exceção com aceite de risco.
5. **Não esperar** o upstream: o "coming soon" de Telegram não tem data nem garantia de ser open-source; e o Slack do autor não é reutilizável.

---

## Fontes

- https://docs.openmausbot.com (home e `/docs/features/automation`)
- https://mausbot.com/pricing
- https://github.com/milind-soni/OpenMausBot — commit `ad8f542` (main, 2026-12-10); `server/routes/channels.ts`, `docs/team-slack.md`, `docs/composio.md`, `docs/mcp-server.md`
- https://github.com/rafacpti23/openmausbot — fork, 0 à frente / 3 atrás do upstream em 2026-12-10
- https://github.com/rafacpti23/hermes_saas — `app/api/channels.py`, `app/core/channels/telegram.py`, `app/core/channels/whatsapp.py` (main)
- `~/workspace/hermes-saas/entendimento.md` (levantamento do Hermes SaaS, 2026-12-10)
- `~/workspace/openmouse-cloud/orchestrator/main.go` (estado atual do orquestrador: sem endpoints de canais)
- `~/workspace/openmouse-cloud/openmausbot-notas.md` (exploração do fork/upstream, 2026-12-10)
