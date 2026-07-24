-- =============================================================================
-- Papi Cloud — Tabela de mapeamento User <> Hermes Instance
-- Roda no Supabase da Papi (nao no orchestrator).
-- =============================================================================

create table if not exists public.hermes_instances (
  id            uuid default gen_random_uuid() primary key,
  user_id       uuid not null references auth.users(id) on delete cascade,
  instance_id   text not null unique,       -- ex: "hermes-papi-fin-f8067a"
  tenant_id     text not null,              -- ex: "papi-final"
  plan          text not null default 'free',
  model         text default 'hermes-papi',
  status        text not null default 'active',  -- active | suspended | deleted
  api_url       text,                       -- ex: "https://agent-papi-fin.papi.api.br"
  api_key       text,                       -- chave do tenant pra API do Hermes (NAO a master key)
  dashboard_url text,                       -- ex: "http://localhost:9642" (prod: https://...)
  dashboard_user     text default 'admin',
  dashboard_password text,                  -- gerada pelo orchestrator
  omniroute_key_id   text,                  -- ID da subkey no OmniRoute
  port          int,
  created_at    timestamptz default now(),
  updated_at    timestamptz default now()
);

-- Index para buscar rapido por user
create index if not exists idx_hermes_instances_user_id 
  on public.hermes_instances(user_id);

-- RLS: usuario so ve as proprias instancias
alter table public.hermes_instances enable row level security;

create policy "Users can view own instances"
  on public.hermes_instances for select
  using (auth.uid() = user_id);

create policy "Users can insert own instances"
  on public.hermes_instances for insert
  with check (auth.uid() = user_id);

create policy "Users can update own instances"
  on public.hermes_instances for update
  using (auth.uid() = user_id);

-- Trigger pra atualizar updated_at
create or replace function public.update_hermes_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

create trigger trg_hermes_updated_at
  before update on public.hermes_instances
  for each row execute function public.update_hermes_updated_at();
