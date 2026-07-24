# Papi Cloud — Integração Hermes Orchestrator

Esta pasta contém o cliente e o guia para plugar o HERMES SAAS diretamente na **Papi Cloud (TanStack Start + Supabase)**. Sem SDKs pesados, apenas chamadas server-to-server seguras que garantem que sua Master Key nunca vaze pro browser do cliente.

## 0. Como funciona a arquitetura

A Papi Cloud tem um Supabase (autenticação de usuários, DB) e um front/back TanStack Start. O Orchestrator do Hermes roda separado (numa VPS com Docker).
**Seu TanStack Start fará a ponte entre o browser do usuário e o Orchestrator.**

## 1. Copiar Arquivos

Copie a pasta `src` daqui para dentro do repo da Papi Cloud:
```bash
cp -r papi-integration/src/* /caminho/para/papi-cloud/src/
```

## 2. Variáveis de Ambiente no TanStack Start

No arquivo `.env` (ou `.env.local`) da Papi, configure:
```env
# URL do orchestrator. Local: http://localhost:8000
# Prod: https://orchestrator.papi.api.br (a API em python)
HERMES_ORCHESTRATOR_URL=http://localhost:8000

# Aquela MASTER_KEY que criamos:
HERMES_MASTER_KEY=sk-orc-troque-isso-por-32-chars-aleatorios
```

## 3. Banco de Dados (Supabase da Papi)

Rode o script `supabase/hermes_instances.sql` no Supabase SQL Editor do projeto da Papi (não confunda com o Supabase do Orchestrator, que nós desligamos pra desenvolvimento local).
Isso cria a tabela que liga o ID do usuário da Papi à instância que o Orchestrator criar.

## 4. O Fluxo de Assinatura (Billing) e Uso na UI

### No plano pago (Signup/Webhook)
Quando o Asaas confirmar o pagamento (num webhook ou página de sucesso dentro do TanStack), você invoca:

```tsx
import { createHermesInstance } from "~/server/hermes";

// Dentro do seu route handler ou Server Function:
const instance = await createHermesInstance({ data: { tenantId: user.id, plan: "pro" } });

// Salva no Supabase da Papi
await supabase.from("hermes_instances").insert({
  user_id: user.id,
  instance_id: instance.instance_id,
  tenant_id: user.id,
  // ... resto dos campos (incluindo dashboard_url e dashboard_password retornado)
});
```

### Na listagem do Dashboard Papi
Você usa o `shadcn` e o `@tanstack/react-query`:

```tsx
'use client';
import { useQuery } from "@tanstack/react-query";
import { listHermesInstances } from "~/server/hermes";
import { Button } from "@/components/ui/button";

export function AgentDashboard() {
  const { data, isLoading } = useQuery({
    queryKey: ["hermes-instances"],
    queryFn: () => listHermesInstances({ data: { tenantId: "ID_DO_USER" } }),
  });

  if (isLoading) return <div>Carregando...</div>;

  return (
    <div className="grid gap-4">
      {data?.map(inst => (
        <div key={inst.instance_id} className="p-4 border rounded-md">
          <h2 className="font-bold">Agente: {inst.container_name}</h2>
          <p>Status: {inst.status}</p>
          <div className="mt-4 bg-muted p-2 rounded">
            <div>URL do Dashboard: <a href={inst.dashboard_url} target="_blank">{inst.dashboard_url}</a></div>
            <div>User: {inst.dashboard_user}</div>
            <div>Password: {inst.dashboard_password}</div>
          </div>
          <Button asChild className="mt-2">
            <a href={inst.dashboard_url} target="_blank">Acessar Web UI</a>
          </Button>
        </div>
      ))}
    </div>
  );
}
```

### Inadimplência (Falta de pagamento)
Quando o Asaas notificar overdue (vencido):
```ts
// Webhook do Asaas bate aqui
await suspendHermesInstance({ data: { instanceId: instance_id_do_banco } });
await supabase.from('hermes_instances').update({ status: 'suspended' }).eq('instance_id', instance_id_do_banco);
```

Pagou a fatura atrasada?
```ts
await resumeHermesInstance({ data: { instanceId: instance_id_do_banco } });
await supabase.from('hermes_instances').update({ status: 'active' }).eq('instance_id', instance_id_do_banco);
```

## Por que foi feito assim?

O Zod e as ferramentas do `tanstack/start/server` protegem o contrato — se o Orchestrator mudar, o type checker da Papi grita. Como Server Functions rodam no backend Edge/Node.js, sua `MASTER_KEY` jamais aparece na aba Network do Chrome do cliente. A segurança está blindada!
