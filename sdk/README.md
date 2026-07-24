# @papi/hermes-sdk

SDK TypeScript para consumir o **Papi Hermes Orchestrator**.

## Instalação

```bash
npm install @papi/hermes-sdk

# desenvolvimento local (do monorepo):
npm install file:../sdk
```

## Setup

```typescript
import { Hermes } from '@papi/hermes-sdk';

const hermes = new Hermes({
  baseUrl: process.env.HERMES_ORCHESTRATOR_URL!,  // https://orchestrator.papi.api.br
  apiKey: process.env.HERMES_MASTER_KEY!,
});
```

> ⚠️ **Nunca exponha `HERMES_MASTER_KEY` no frontend.** Use uma Supabase Edge Function como BFF que faz o proxy pro orquestrador.

## Uso rápido

### Instâncias

```typescript
// criar
const inst = await hermes.instances.create({
  tenantId: 'tenant-uuid-123',
  plan: 'free',  // 'free' | 'pro' | 'business'
});
console.log(inst.apiUrl);  // https://agent-tenant-u.papi.api.br
console.log(inst.apiKey);  // Bearer token pro cliente usar

// listar do tenant
const all = await hermes.instances.list('tenant-uuid-123');

// detalhe
const one = await hermes.instances.get('hermes-abc123-x7y2');

// suspender (não pagou)
await hermes.instances.suspend('hermes-abc123-x7y2');

// reativar (pagou)
await hermes.instances.resume('hermes-abc123-x7y2');

// deletar permanente (container + volume + sub-key)
await hermes.instances.delete('hermes-abc123-x7y2', true);

// ver uso
const usage = await hermes.instances.getUsage('hermes-abc123-x7y2');
console.log(usage.costUsd, usage.tokensIn, usage.tokensOut);
```

### Canais

```typescript
// conectar Telegram
const tg = await hermes.channels.connect('hermes-abc123-x7y2', {
  channel: 'telegram',
  credentials: { token: '123456:ABC-DEF...' },
});
console.log(tg.metadata.bot_username);

// conectar WhatsApp — retorna QR pro cliente escanear
const wa = await hermes.channels.connect('hermes-abc123-x7y2', {
  channel: 'whatsapp',
  credentials: { session_name: 'minha-loja' },
});
console.log(wa.metadata.qr);  // string base64 do QR code

// listar canais conectados
const canais = await hermes.channels.list('hermes-abc123-x7y2');

// desconectar
await hermes.channels.disconnect('hermes-abc123-x7y2', 'telegram');
```

### Health check

```typescript
const health = await hermes.health.check();
console.log(health.dockerOk, health.omnirouteOk, health.instancesCount);
```

## Supabase Edge Function como BFF

No frontend (React/Vite), nunca chame o orquestrador diretamente. Use uma Edge Function:

```typescript
// supabase/functions/hermes-proxy/index.ts
import { serve } from 'https://deno.land/std@0.168.0/http/server.ts';

const ORCHESTRATOR_URL = Deno.env.get('HERMES_ORCHESTRATOR_URL')!;
const MASTER_KEY = Deno.env.get('HERMES_MASTER_KEY')!;

serve(async (req: Request) => {
  // 1. valida que o usuário tá logado
  const authHeader = req.headers.get('Authorization') || '';
  const supabaseUser = await validateSupabaseToken(authHeader);
  if (!supabaseUser) {
    return new Response('Unauthorized', { status: 401 });
  }

  // 2. extrai path e método do body
  const { method, path, body } = await req.json();

  // 3. proxy pro orquestrador
  const r = await fetch(`${ORCHESTRATOR_URL}${path}`, {
    method,
    headers: {
      'Authorization': `Bearer ${MASTER_KEY}`,
      'Content-Type': 'application/json',
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  return new Response(r.body, {
    status: r.status,
    headers: { 'Content-Type': 'application/json' },
  });
});
```

## Uso com MCP (Codex)

O MCP server do orquestrador (porta 8765) expõe as mesmas operações como tools
que o Codex pode invocar enquanto desenvolve o Papi. Configure no Codex:

```toml
# ~/.codex/config.toml
[mcp_servers.papi-hermes]
command = "node"
args = ["/Users/voce/projetos/papi-hermes-orchestrator/mcp-server/dist/index.js"]
env = {
  ORCHESTRATOR_URL = "http://localhost:8000",
  MASTER_KEY = "sk-orc-..."
}
```

Aí no Codex você pode pedir:

> "Cria uma página `/agents` no painel Papi com uma tabela mostrando as instâncias do tenant logado, com botões de criar, pausar e deletar."

O Codex vai invocar as tools `list_hermes_instances`, `create_hermes_instance`, etc. automaticamente.

## Build

```bash
npm install
npm run build
# output: dist/
```

## Tipos

```typescript
import type {
  HermesInstance,
  ChannelInfo,
  UsageInfo,
  HealthInfo,
  Plan,
  InstanceStatus,
  ChannelType,
} from '@papi/hermes-sdk';
```

## Erros

```typescript
import { HermesHttpError } from '@papi/hermes-sdk';

try {
  await hermes.instances.create({ tenantId: '...', plan: 'pro' });
} catch (e) {
  if (e instanceof HermesHttpError) {
    console.error(e.status, e.body);  // 502, { detail: "omniroute error" }
  }
}
```
