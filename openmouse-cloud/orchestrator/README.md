# Open Mouse Cloud — Orquestrador (Go)

Orquestrador SaaS multi-tenant do Open Mouse Cloud. Um container
OpenMausBot por cliente. O OpenMausBot **não foi reescrito** — ele roda
como container (imagem oficial `ghcr.io/milind-soni/openmausbot:stable`).
O que é Go aqui é só o orquestrador: leve, sem dependências pesadas
(só SQLite via `mattn/go-sqlite3` e bcrypt via `golang.org/x/crypto`).

## O que usa

| Coisa | Tecnologia |
|---|---|
| Banco | **SQLite local** (`data/openmouse-cloud.db`) — nada de Supabase. Tabelas: `instances`, `users`, `sessions`, `config`. |
| Auth da API | Master key via `Authorization: Bearer <MASTER_KEY>` — é o que a Papi vai usar depois para criar instâncias e repassar os dados de acesso ao cliente. |
| Auth do painel | Login com usuário e senha (bcrypt, nunca em texto claro), sessão por cookie (12h). |
| Containers | Docker CLI (`docker run/pause/unpause/rm`), 1 container + 1 volume por tenant. |
| Imagem | `OPENMOUSE_IMAGE` (padrão `ghcr.io/milind-soni/openmausbot:stable`). |

## Rodar

```bash
cd orchestrator
export PATH=$PATH:/usr/local/go/bin   # Go 1.23+ (nesta VM: /usr/local/go)
go build -o openmouse-cloud .
MASTER_KEY='troque-esta-chave' \
ADMIN_USER=admin ADMIN_PASSWORD='senha-forte' \
PORT=8000 ./openmouse-cloud
```

Painel: http://localhost:8000/ — faça login com o usuário admin.
API: http://localhost:8000/v1/instances (Bearer master key).

Variáveis de ambiente:

| Variável | Padrão | Para quê |
|---|---|---|
| `PORT` | `8000` | Porta do orquestrador |
| `DATA_DIR` | `./data` | Onde fica o SQLite |
| `MASTER_KEY` | `dev-master-key-change-me` | Chave da API (troque em produção!) |
| `ADMIN_USER` | `admin` | Usuário admin inicial |
| `ADMIN_PASSWORD` | `admin123` | Senha inicial — **troque na primeira vez** |
| `OPENMOUSE_IMAGE` | `ghcr.io/milind-soni/openmausbot:stable` | Imagem do OpenMausBot por tenant |
| `OPENMOUSE_CONTAINER_PORT` | `8799` | Porta do harness dentro do container |
| `HOST_PORT_START` | `9100` | Primeira porta do host para tenants |
| `PUBLIC_URL_TEMPLATE` | `http://localhost:{port}` | Base da URL pública (trocar por domínio na VPS) |
| `DOCKER_BIN` | `docker` | Caminho do binário Docker |

## Trocar a senha do admin

No painel: botão **Trocar senha** (canto superior direito).
Ou: pare o orquestrador, apague o usuário no SQLite e suba de novo
com `ADMIN_PASSWORD` novo — o usuário é recriado na inicialização:

```bash
sqlite3 data/openmouse-cloud.db "DELETE FROM users WHERE username='admin';"
ADMIN_USER=admin ADMIN_PASSWORD='nova-senha-forte' ./openmouse-cloud
```

A senha é guardada só como hash bcrypt. Nunca fica em texto claro.

## Endpoints

| Método | Rota | Auth | O quê |
|---|---|---|---|
| GET | `/health` | — | Saúde do orquestrador + se o Docker está disponível |
| GET | `/` | — | Painel administrativo |
| POST | `/api/login` | — | Login do painel `{username, password}` → cookie de sessão |
| POST | `/api/logout` | sessão | Encerra a sessão |
| GET | `/api/me` | sessão/Bearer | Quem está logado |
| POST | `/api/change-password` | sessão | Troca a própria senha `{old_password, new_password}` |
| POST | `/v1/instances` | Bearer/sessão | Criar instância `{tenant, plan}` → sobe o container, gera a URL de pareamento |
| GET | `/v1/instances` | Bearer/sessão | Listar instâncias |
| GET | `/v1/instances/{id}` | Bearer/sessão | Detalhe da instância |
| GET | `/v1/instances/{id}/usage` | Bearer/sessão | Uso (ainda não exposto pelo OpenMausBot — retorna `null` com nota) |
| POST | `/v1/instances/{id}/pause` | Bearer/sessão | Pausar o container |
| POST | `/v1/instances/{id}/resume` | Bearer/sessão | Retomar o container |
| DELETE | `/v1/instances/{id}` | Bearer/sessão | Remover container + volume |

### Resposta de criação (o que a Papi vai repassar ao cliente)

```json
{
  "instance": { "id": "...", "tenant": "cliente-acme", "plan": "pro",
    "status": "running", "endpoint": "http://localhost:9100",
    "pairing_url": "http://localhost:9100/pair#code=...", "...": "..." },
  "access": {
    "endpoint": "http://localhost:9100",
    "pairing_url": "http://localhost:9100/pair#code=...",
    "pairing_code": "...",
    "host_port": 9100,
    "container_name": "omc-...",
    "plan": "pro", "tenant": "cliente-acme"
  }
}
```

O cliente final recebe **só a URL de pareamento** e abre no app
OpenMausBot (＋ → Connect to a server) ou no navegador.

## Como funciona por dentro

1. `POST /v1/instances` valida tenant (só `a-z0-9-`) e plano (`free|pro|business`).
2. Aloca a próxima porta livre a partir de `HOST_PORT_START` (9100).
3. `docker run -d` com a imagem do OpenMausBot, volume `omc-<id>-data:/data`,
   `OMB_LAN=1` (o harness só escuta em loopback dentro do container; com
   `OMB_LAN=1` ele responde a IPs privados, e o IP do Docker é privado),
   `OMB_PUBLIC_URL=<endpoint>` e `OMB_SERVER_NAME=<tenant>`.
4. Espera o harness responder em `/api/health` (até ~2 min).
5. Roda `docker exec <container> openmausbot pair` e extrai o link
   `…/pair#code=…` da saída. Se não conseguir, a instância fica
   `running` com `pairing_note` explicando como gerar manualmente.
6. Pausar = `docker pause`; retomar = `docker unpause`; remover =
   `docker rm -f` + `docker volume rm` (apaga os dados do tenant).

## O que NÃO tem (fica para depois)

Billing, Asaas, domínio/TLS, VPS, suspensão automática por falta de
pagamento e integração com a Papi Cloud — a API já devolve os dados de
acesso para a Papi consumir, mas a integração em si não foi construída.

## Custo por instância (medido na documentação do OpenMausBot)

Servidor parado ~1 GB de RAM; cada bot trabalhando ~700 MB. Leve isso
em conta ao dimensionar a VPS — ver `../leveza-openmausbot.md`.
