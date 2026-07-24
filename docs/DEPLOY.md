# Deploy Guide

## Setup inicial na VPS

### 1. Instalar Docker

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# logout/login pra aplicar
```

### 2. Configurar DNS wildcard

No painel do seu provedor de DNS (Cloudflare, Registro.br, etc):

```
Tipo: A
Nome: *.papi.api.br
Valor: <IP da VPS>
TTL: 300
```

### 3. Caddy como reverse proxy

```bash
sudo apt install -y caddy
```

Crie `/etc/caddy/Caddyfile`:

```caddy
# Wildcard com on-demand TLS
*.papi.api.br, papi.api.br {
    tls admin@papi.com.br
    
    # Orquestrador API + docs
    @orchestrator host orchestrator.papi.api.br
    handle @orchestrator {
        reverse_proxy localhost:8000
    }
    
    # MCP server
    @mcp host mcp.papi.api.br
    handle @mcp {
        reverse_proxy localhost:8765
    }
    
    # Agentes — roteamento por subdomínio
    # Cada tenant tem um container em porta diferente (8642+N)
    # Solução 1: simples, se você tem poucos tenants
    #   agent-abc12345.papi.api.br → host:8642 (mapa fixo)
    
    # Solução 2: usa o registro de containers pra descobrir a porta
    # Esse bloco lê de um arquivo gerado pelo orquestrador
    @tenants host agent-*.papi.api.br
    handle @tenants {
        # pega tenant ID do subdomínio
        # (precisa de módulo dinâmico — ver snippet abaixo)
        reverse_proxy {args[0]} localhost
    }
}
```

**Solução 2 completa** (Caddy com módulo `host` matcher dinâmico):

Instale o Caddy com módulo `host_match`:

```bash
xcaddy build --with github.com/lucaslorentz/caddy-docker-proxy/v2
```

E use `caddy-docker-proxy` pra ele auto-detectar containers Docker com label:

```caddy
{
    auto_https on
}

*.papi.api.br {
    tls admin@papi.com.br
    reverse_proxy {labels.port}  # pega do label do container
}
```

Adicione nos containers (no `docker_mgr.py`, na chamada `containers.run`):

```python
labels={
    "caddy": "agent-*.papi.api.br",
    "caddy.reverse_proxy": "{{upstreams 8642}}",
    # ... seus outros labels
}
```

### 4. Variáveis de ambiente obrigatórias

Edite `/opt/hermes-orchestrator/.env` (vou usar essa path):

```env
ORCHESTRATOR_MASTER_KEY=<openssl rand -hex 32>
OMNIROUTE_BASE_URL=https://ai.ramelseg.com.br
OMNIROUTE_MANAGE_KEY=sk-or-...
HERMES_IMAGE=nousresearch/hermes-agent:stable
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=eyJ...
ASAAS_WEBHOOK_SECRET=...
ALLOWED_ORIGINS=https://papi.api.br,http://localhost:5173
MCP_ENABLED=true
MCP_PORT=8765
MCP_MASTER_TOKEN=<openssl rand -hex 32>
TENANT_DOMAIN_BASE=papi.api.br
TENANT_DOMAIN_PREFIX=agent
```

### 5. Subir

```bash
cd /opt/hermes-orchestrator
docker compose up -d --build

# verifica logs
docker compose logs -f orchestrator

# testa health
curl -H "Authorization: Bearer $ORCHESTRATOR_MASTER_KEY" http://localhost:8000/health
```

### 6. Configurar Caddy auto-start

```bash
sudo systemctl enable caddy
sudo systemctl start caddy
```

---

## Atualização

```bash
cd /opt/hermes-orchestrator
git pull
docker compose down
docker compose up -d --build
```

---

## Backup

O estado crítico vive em:

- **Volumes Docker** (`hermes-data-{tenant_id}`) — memória, skills, sessions dos tenants
- **Supabase** — metadata das instâncias, audit log
- **OmniRoute** — sub-keys

Backup recomendado:

```bash
# 1. Backup volumes (raro: cada tenant é ~100MB, escala linear)
docker run --rm \
    -v $(docker volume ls -q | grep hermes-data):/source:ro \
    -v /backup:/dest \
    alpine tar czf /dest/hermes-volumes-$(date +%F).tar.gz -C /source .

# 2. Backup Supabase (use o dashboard deles ou pg_dump)

# 3. OmniRoute não precisa de backup (você tem o master key lá)
```

---

## Monitoramento

### Health check

```bash
# a cada minuto, via cron
*/1 * * * * curl -sf -H "Authorization: Bearer $ORCHESTRATOR_MASTER_KEY" https://orchestrator.papi.api.br/health || echo "ORCHESTRATOR DOWN" | mail -s "alert" admin@papi.com.br
```

### Logs

```bash
# orquestrador
docker compose logs -f orchestrator

# tenant específico
docker logs -f hermes-abc12345-x7y2

# todos os tenants
docker ps -q --filter "label=managed_by=papi-orchestrator" | xargs -I {} docker logs -f {}
```

### Métricas (opcional, fase 2)

Adicione `prometheus-fastapi-instrumentator` e exponha `/metrics`:

```python
# app/main.py
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app)
```

---

## Hardening de segurança

### Firewall

```bash
# Só permite HTTP/HTTPS público
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# SSH só do seu IP (ou use Tailscale)
sudo ufw allow from YOUR_IP to any port 22

# Bloqueia acesso direto à porta 8000 e 8765
sudo ufw deny 8000
sudo ufw deny 8765

sudo ufw enable
```

### Tailscale (recomendado)

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up

# Caddy escuta só na interface tailscale
# Orquestrador só aceita chamadas da rede tailscale
```

### Não commitar .env

Já está no `.gitignore`, mas reforçando: **nunca** faça push de `.env`. Use um secret manager (Doppler, Infisical, ou o `secret` tool do Mavis).

---

## Troubleshooting

### "docker.sock permission denied"

```bash
sudo usermod -aG docker $USER
# logout/login
```

### "OMNIROUTE_BASE_URL não setado"

Verifique se `.env` existe e tem todas as variáveis:

```bash
docker compose config | grep -i omniroute
```

### Container do tenant não sobe

```bash
docker logs hermes-{tenant}-{hash}
# geralmente: API key inválida, porta ocupada, ou OOM
```

### Asaas webhook não chega

1. URL pública acessível: `curl https://orchestrator.papi.api.br/v1/webhooks/asaas`
2. Caddy tá roteando pro orquestrador
3. `ASAAS_WEBHOOK_SECRET` no `.env` bate com o que tá no painel Asaas
