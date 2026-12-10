# OpenMausBot Cloud — Teste (2026-12-10, de madrugada)

> Nota de auditoria (2026-12-10): os números abaixo são os do momento do
> teste. O painel foi editado depois (logo, QR e código de pareamento) e
> hoje tem 13.493 bytes, não 12.037. O Go também não está mais instalado
> nesta VM (`/usr/local/go` não existe; `go` fora do PATH) — para rodar de
> novo, instale o Go 1.23+ antes de seguir o § 7.

> Teste de verdade, sem fingir: o que passou, passou; o que travou, está
> escrito aqui com o motivo.

## Decisões aplicadas neste teste
- **Banco: SQLite local** (`data/openmouse-cloud.db`), não Supabase.
- **Painel admin com login** (usuário/senha, bcrypt) — ver `orchestrator/README.md`.
- **API devolve os dados de acesso** (`access`: endpoint + URL de pareamento + credenciais quando houver) para a Papi repassar ao cliente depois. Integração com a Papi **não** construída.
- **Orquestrador em Go; OpenMausBot continua como container** (não reescrito).
- **Gateway: nada cortado** — análise de leveza em `leveza-openmausbot.md`, protótipo Go em `gateway-go-prototipo/`.

## Ambiente
- VM Ubuntu 24.04. Go **não estava instalado** — instalado 1.23.4 (depois o `go get` subiu o toolchain para 1.26.12 por causa do `golang.org/x/crypto`).
- Docker **não estava instalado** — ver § 3, que virou uma saga.
- Imagem do tenant: `ghcr.io/milind-soni/openmausbot:stable` (padrão, configurável por `OPENMOUSE_IMAGE`).

## 1. Build — PASSOU
```bash
cd ~/workspace/openmouse-cloud/orchestrator
go build -o /tmp/omc-test .
# BUILD_OK — binário de 14 MB, sem warnings do go vet
```

## 2. Orquestrador sem Docker — PASSOU (comportamento esperado)
Subido com `DATA_DIR=/tmp/omc-test-data MASTER_KEY=test-key-123 ADMIN_USER=admin ADMIN_PASSWORD=admin123`, porta 8000.

| Teste | Resultado |
|---|---|
| `GET /health` | `{"status":"ok","docker_available":false,"image":"ghcr.io/milind-soni/openmausbot:stable",...}` |
| `POST /api/login` (admin/admin123) | `{"user":"admin"}` + cookie de sessão |
| `GET /api/me` (cookie) | `{"user":"admin"}` |
| `GET /v1/instances` (Bearer) | `{"count":0,"instances":[]}` |
| `POST /v1/instances` sem Docker | **HTTP 503** — `Docker não está disponível nesta máquina` (resposta honesta, não fingiu criar) |
| `GET /` | Painel HTML servido (login + dashboard, 12.037 bytes) |
| SQLite | Tabelas `users`, `sessions`, `instances`, `config` criadas; senha guardada como hash bcrypt (`$2a$10$...`), nunca em texto claro |
| `POST /api/change-password` | **PASSOU** — trocou admin123 → nova-senha-456, login com a nova funcionou, voltou para admin123, e login com senha errada foi rejeitado (`usuário ou senha inválidos`) |

## 3. Docker nesta VM — NÃO RODA CONTAINER (limite do ambiente, não do código)
Tentativas, em ordem:
1. `apt-get install docker.io`: o `apt-get update` ficou **travado 14 min** no espelho Azure da Ubuntu; matei o processo. Sem `update`, o pacote não existe nas listas em cache (`Unable to locate package docker.io`).
2. Binários estáticos do Docker 27.3.1 (`download.docker.com`): baixou e instalou OK. `dockerd` subiu com `--iptables=false --bridge=none --ip-forward=false --ip-masq=false` (iptables/nft e IP forwarding são **bloqueados** nesta VM — `Operation not permitted`).
3. `docker run hello-world`: o daemon sobe, a imagem baixa, mas o **init do container falha** — primeiro `unable to join session keyring` (resolvido com runtime `runc --no-new-keyring` via wrapper), depois `error during container init: operation not permitted`, igual com `--privileged`, `--security-opt seccomp=unconfined` e `--cap-add=SYS_ADMIN`. A VM bloqueia as syscalls de init do container.
4. `/tmp` é tmpfs de 512 MB e encheu no meio (tarballs do Go e do Docker) — limpo, downloads movidos para `~/docker-tmp` (`/home` tem 149 GB livres).

**Conclusão honesta:** o Docker daemon roda nesta VM, mas **nenhum container sobe aqui**. O ciclo criar/pausar/retomar/remover com o OpenMausBot de verdade **não foi provado nesta VM** — precisa ser provado na VPS (ou numa máquina com Docker de verdade). O orquestrador está pronto para isso: ele só chama o CLI `docker`.

## 4. Ciclo completo com Docker simulado — PASSOU (lógica do orquestrador provada)
Como containers reais não sobem aqui, o teste usou um substituto
documentado: `test/fake-docker` (script que simula os comandos Docker que
o orquestrador usa) + `test/fake-harness.py` (responde `/api/health` com
`{"app":"openmausbot"}`). **Isto prova a lógica do orquestrador, NÃO o
OpenMausBot de verdade.**

Orquestrador subido com `DOCKER_BIN=.../test/fake-docker`, dados em `/tmp/omc-test2-data`:

| Passo | Resultado |
|---|---|
| `POST /v1/instances` `{tenant: teste-acme, plan: pro}` | **HTTP 201**, status `running`, endpoint `http://localhost:9100`, `pairing_url` `http://localhost:9100/pair#code=mbx-fake-test-123`, bloco `access` completo |
| `GET /v1/instances/{id}` | `running`, endpoint e pairing URL presentes |
| `GET http://localhost:9100/api/health` | `{"app":"openmausbot","status":"ok"}` |
| `POST .../pause` | status `paused`; o health **para de responder** (pausado de verdade no fake) |
| `POST .../resume` | status `running`; o health **volta a responder** |
| `GET /v1/instances` | `count: 1` |
| `GET .../usage` | `usage: null` + nota honesta (OpenMausBot não expõe uso por API) |
| `DELETE /v1/instances/{id}` | status `deleted`; container e volume removidos no fake |
| Segunda instância `cliente-dois` | porta **9101** (alocação sequencial OK), `running`, pairing URL própria |
| Sem auth | **401** |
| Tenant inválido / plano inválido | **400** com mensagem clara |
| Listagem com cookie de sessão do painel | `count: 2` — o painel usa a mesma API |
| Painel HTML | HTTP 200, 12.037 bytes |

Depois do teste, as 2 instâncias foram removidas (`deleted` no SQLite) e o orquestrador de teste foi parado.

## 5. Análise do Gateway — ENTREGUE (ver `leveza-openmausbot.md`)
- **Achado central: não existe um componente chamado "Gateway"** no OpenMausBot (busca por `gateway` no código: 0 resultados). O "Gateway" é a camada servidora por tenant: harness Node + Caddy + pareamento/auth + relay + webhooks.
- `server/index.ts` tem 1.175.263 bytes / 31.604 linhas, ~150 módulos de rotas.
- 12 otimizações priorizadas, **sem cortar nada**, todos os ganhos marcados como ESTIMATIVA (não medidos no upstream).
- Migração para Go: reescrever o Gateway inteiro é **inviável no curto prazo** (meses, alto risco); Go como camada separada na frente do Node (strangler fig) é **viável e recomendado**, com plano em 6 fases.
- Protótipo Go em `gateway-go-prototipo/`: stdlib só, **8/8 testes passando** (re-conferido aqui: `ok omb-gateway-go 0.036s`), binário ~8,9 MB, RSS ~7 MB em idle, `/api/health` devolvendo `{"app":"openmausbot"}` e pareamento de uso único com expiração.

## 6. O que NÃO foi testado
- Subida real do OpenMausBot (bloqueado pelo § 3 — precisa da VPS).
- Geração real da URL de pareamento (depende do item acima; o fluxo está documentado em `openmausbot-notas.md`: `docker exec <container> openmausbot pair`).
- Painel clicado no navegador (só servido e conferido via curl; o JS usa a mesma API já testada).
- Concorrência (duas criações ao mesmo tempo) — o `next_port` usa o SQLite, mas não foi testado sob carga.
- Produção: sem TLS, sem domínio, sem billing — fora do escopo desta noite.

## 7. Como rodar (resumo)
```bash
cd ~/workspace/openmouse-cloud/orchestrator
export PATH=$PATH:/usr/local/go/bin
go build -o openmouse-cloud .
MASTER_KEY='troque-esta-chave' ADMIN_USER=admin ADMIN_PASSWORD='senha-forte' \
  PORT=8000 ./openmouse-cloud
# Painel: http://localhost:8000/ | API: http://localhost:8000/v1/instances
```
Detalhes, variáveis e troca de senha: `orchestrator/README.md`.
