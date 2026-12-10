# OpenMausBot Cloud — Plano direto

Rafa, dorme tranquilo. Isto é o que fica planejado para fazer, sem Hermes.

## Decisão
- **Fora:** Hermes Agent. Nada do `hermes_saas` como produto.
- **Dentro:** OpenMausBot, a partir do teu fork `rafacpti23/openmausbot` — confirmado que existe, README: "The open-source Grok Bot alternative: your own team of AI bots, in a chat app."
- **Produto:** OpenMausBot Cloud — SaaS, mesma estrutura do Hermes SaaS, só trocando o motor.

## O que o sistema vai ser
1. Cliente compra no Papi Cloud → 1 clique → sobe 1 container OpenMausBot só dele.
2. Cliente recebe **só a URL de pareamento** do OpenMausBot. É ela que conecta o bot dele.
3. Cada usuário tem o seu endpoint próprio. Domínio final a definir depois — não é `papi.ai.br` por enquanto.
4. VPS a definir depois. Agora: estrutura local + teste funcionando.

## O que vou construir (nesta ordem)
1. **Orquestrador em Go** — mesma estrutura do `hermes_saas`, mas reescrito em Go (leve, sem dependências pesadas), com **SQLite local** no lugar do Supabase, trocando:
   - imagem Hermes → imagem oficial do OpenMausBot (`ghcr.io/milind-soni/openmausbot:stable`) — é a imagem do **upstream**, não do fork: o fork `rafacpti23/openmausbot` ainda não publica imagem própria, então nada do fork é usado pelo orquestrador hoje
   - sub-key OmniRoute / budget LLM → o que o OpenMausBot precisar (login do engine ou chave de API do workspace, por tenant) — **a definir, não implementado**: o orquestrador atual só passa `OMB_LAN`, `OMB_PUBLIC_URL` e `OMB_SERVER_NAME` ao container
   - `agent-{tenant}.papi.api.br` → endpoint por instância, domínio a definir
2. **Endpoints (REST, com master key Bearer — o painel usa a mesma API com cookie de sessão)**
   - `POST /v1/instances` — criar instância (tenant, plano) → sobe container → devolve endpoint + URL de pareamento
   - `GET /v1/instances` — listar instâncias
   - `GET /v1/instances/{id}` — detalhe + status + URL de pareamento
   - `POST /v1/instances/{id}/pause` — pausar container
   - `POST /v1/instances/{id}/resume` — retomar container
   - `DELETE /v1/instances/{id}` — remover instância + volume (a confirmação é no painel; a API remove direto, sem confirmação)
   - `GET /v1/instances/{id}/usage` — hoje retorna `null` com nota, porque o OpenMausBot não expõe uso por API
   - `GET /health` — saúde do orquestrador
3. **Painel administrativo (teu)**
   - Ver instâncias subidas, status (rodando / pausada / erro), endpoint, URL de pareamento, plano, data de criação.
   - Ações: pausar, retomar, remover.
   - Painel administrativo caprichado (busca/filtro, status claro, URL de pareamento bem visível — ver "Decisões novas" abaixo). Não é o painel do cliente final.
4. **Teste funcionando**
   - Subir orquestrador local + 1 instância de teste.
   - Provar: criou, pausou, retomou, removeu — e a URL de pareamento apareceu.
   - Te mostrar funcionando, com os endpoints e o painel.
5. **Depois, fora deste passo**
   - Tu implementas no site/landing da Papi e no painel Cloud da Papi: botão comprar → chama `POST /v1/instances` → mostra a URL de pareamento ao cliente.
   - Produção na VPS, com domínio, TLS, billing/Asaas e suspensão por falta de pagamento — só depois que o teste local estiver ok.

## Decisões novas do Rafa (2026-12-10, de madrugada)
- **Banco: SQLite local, não Supabase.** Instâncias, usuários e credenciais ficam no SQLite — mais simples e leve.
- **Painel administrativo caprichado:** não é só uma lista — status claro, busca/filtro, ações de pausar/retomar/remover visíveis, e a URL de pareamento bem visível para copiar.
- **Login com usuário e senha:** o painel admin tem login, senha com hash (nunca em texto claro). Usuário admin inicial criado por variável de ambiente; como trocar a senha está documentado no README do orquestrador.
- **Dados de acesso via API para a Papi:** a API de criação de instância devolve os dados de acesso (endpoint + URL de pareamento + credenciais, quando houver), para a Papi repassar ao cliente depois. A integração com a Papi NÃO é construída agora — só a API pronta para isso.
- **Gateway do OpenMausBot:** o Rafa NÃO quer cortar nada do OpenMausBot. O foco é deixar o **Gateway mais leve, sem remover funcionalidades** — otimização, não remoção. Análise em `leveza-openmausbot.md`. Se um Gateway mais leve em Go fizer sentido como camada separada (sem reescrever o OpenMausBot inteiro), avaliar prós, contras e compatibilidade (pareamento, endpoints, protocolos).

## O que fica para depois (não trava agora)
- Domínio final e DNS.
- VPS e onde hospedar.
- Preço/planos e billing (Asaas ou outro).
- Suspensão automática por falta de pagamento.
- Avaliar o PR #1 do `hermes_saas` (contrato HTTP de mensagens por bot com idempotência para o OpenMausBot — ver `~/workspace/hermes-saas/entendimento.md` § 6): não foi incluído no orquestrador novo e ainda não há decisão sobre usar ou não.

## Fork leve + atualização automática — minha opinião
**Ideia boa, mas não como reescrita total a cada update.**

- **Sim, dá para deixar mais leve:** sem reescrever o repo inteiro. O certo é medir primeiro o que pesa (imagem Docker, dependências, build, Electron/desktop, assets) e cortar em camada: imagem multi-stage, só dependências de produção, sem dev/testes/docs no container.
- **Sim, dá para atualizar automaticamente — com regra:** manter o fork sincronizado com o original via merge/rebase, e as tuas mudanças leves como **uma camada separada** (patches / overlay / Dockerfile próprio), não editando os arquivos do original por dentro.
- **O que não funciona:** reescrever os arquivos do original e depois puxar update automático — cada update vai dar conflito e quebrar.
- **Como vou fazer:** sincronização via GitHub Action (ex.: semanal, ou a cada release do original) → aplica os patches → roda teste de fumaça (sobe o container, abre a URL de pareamento) → só atualiza se passar; se falhar, para e avisa, não sobe quebrado. **Status: não iniciado — não existe Action criada.**
- **Passo antes de subir o serviço:** perfilar o fork, listar o que pesa, e decidir o que cortar sem quebrar o pareamento. **Status: parcialmente feito — a análise em `leveza-openmausbot.md` foi só leitura de código; a medição com instância real (passo 0) ainda não foi feita, porque containers não sobem nesta VM.**

## Status da construção (2026-12-10, de madrugada)
- Orquestrador em Go construído em `orchestrator/` (SQLite, login bcrypt, painel admin, API com Bearer). Resultados em `TESTE.md`.
- **Atenção:** containers Docker **não sobem nesta VM** (a VM bloqueia syscalls de init do container). O ciclo criar/pausar/retomar/remover foi provado com Docker simulado (`test/fake-docker`); o teste com o OpenMausBot de verdade precisa ser feito na VPS.
- Análise do Gateway em `leveza-openmausbot.md` + protótipo Go em `gateway-go-prototipo/` (8/8 testes passando).

## Próximo passo quando acordares
O sistema já está construído e testado (com a ressalva do Docker acima). Quando acordares, me diz se queres: (1) subir o teste de verdade na VPS, (2) ajustar alguma coisa no painel ou nos endpoints, ou (3) começar a integração com a Papi Cloud.
