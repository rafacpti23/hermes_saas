-- ============================================
-- Papi Hermes Orchestrator — schema Supabase
-- Rode isso no SQL editor do seu projeto Supabase
-- ============================================

-- 1. Tabela de instâncias (uma por tenant)
CREATE TABLE IF NOT EXISTS hermes_instances (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    instance_id text UNIQUE NOT NULL,            -- ex: "hermes-abc12345-x7y2"
    tenant_id text NOT NULL,                    -- ID do tenant no Papi
    container_name text NOT NULL,
    volume_name text,
    port int,
    api_url text NOT NULL,
    plan text NOT NULL CHECK (plan IN ('free', 'pro', 'business')),
    model text DEFAULT 'anthropic/claude-sonnet-4',
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('provisioning', 'active', 'suspended', 'deleted')),
    omniroute_key_id text,                      -- ID da sub-key no OmniRoute
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now(),
    suspended_at timestamptz,
    deleted_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_hermes_instances_tenant_id ON hermes_instances(tenant_id);
CREATE INDEX IF NOT EXISTS idx_hermes_instances_status ON hermes_instances(status);
CREATE INDEX IF NOT EXISTS idx_hermes_instances_omniroute_key ON hermes_instances(omniroute_key_id);

-- 2. Tabela de canais conectados
CREATE TABLE IF NOT EXISTS hermes_channels (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    instance_id text NOT NULL REFERENCES hermes_instances(instance_id) ON DELETE CASCADE,
    channel text NOT NULL CHECK (channel IN ('telegram', 'whatsapp', 'discord', 'slack')),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'connected', 'disconnected', 'error')),
    metadata jsonb DEFAULT '{}'::jsonb,
    connected_at timestamptz,
    disconnected_at timestamptz,
    created_at timestamptz DEFAULT now(),
    UNIQUE(instance_id, channel)
);

CREATE INDEX IF NOT EXISTS idx_hermes_channels_instance ON hermes_channels(instance_id);

-- 3. Audit log de eventos
CREATE TABLE IF NOT EXISTS hermes_audit_log (
    id bigserial PRIMARY KEY,
    event_type text NOT NULL,                   -- ex: "instance.created", "channel.connected"
    tenant_id text,
    instance_id text,
    payload jsonb DEFAULT '{}'::jsonb,
    created_at timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_hermes_audit_log_tenant ON hermes_audit_log(tenant_id);
CREATE INDEX IF NOT EXISTS idx_hermes_audit_log_event ON hermes_audit_log(event_type);
CREATE INDEX IF NOT EXISTS idx_hermes_audit_log_created ON hermes_audit_log(created_at DESC);

-- 4. RLS (Row Level Security) — cliente só vê as próprias instâncias
ALTER TABLE hermes_instances ENABLE ROW LEVEL SECURITY;
ALTER TABLE hermes_channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE hermes_audit_log ENABLE ROW LEVEL SECURITY;

-- Política: tenant só vê linhas onde tenant_id = auth.uid() do user
-- (assumindo que seu auth.user tem um campo tenant_id — adapte se for diferente)
CREATE POLICY "tenant can see own instances" ON hermes_instances
    FOR SELECT USING (
        tenant_id = (SELECT raw_user_meta_data->>'tenant_id' FROM auth.users WHERE id = auth.uid())
        OR (SELECT raw_user_meta_data->>'role' FROM auth.users WHERE id = auth.uid()) = 'admin'
    );

CREATE POLICY "tenant can see own channels" ON hermes_channels
    FOR SELECT USING (
        instance_id IN (SELECT instance_id FROM hermes_instances WHERE tenant_id = (SELECT raw_user_meta_data->>'tenant_id' FROM auth.users WHERE id = auth.uid()))
    );

-- service_role bypassa RLS automaticamente (usado pelo orquestrador)

-- 5. Trigger pra updated_at
CREATE OR REPLACE FUNCTION trigger_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER set_updated_at_hermes_instances
    BEFORE UPDATE ON hermes_instances
    FOR EACH ROW
    EXECUTE FUNCTION trigger_set_updated_at();

-- 6. View útil: instâncias ativas com contagem de canais
CREATE OR REPLACE VIEW hermes_instances_overview AS
SELECT
    i.*,
    COUNT(c.id) FILTER (WHERE c.status = 'connected') AS connected_channels_count,
    MAX(c.connected_at) AS last_channel_connected_at
FROM hermes_instances i
LEFT JOIN hermes_channels c ON c.instance_id = i.instance_id
GROUP BY i.id;
