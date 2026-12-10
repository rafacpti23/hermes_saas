// OpenMausBot Cloud — orquestrador SaaS em Go.
//
// Um container OpenMausBot por tenant. Sem Supabase, sem Asaas, sem billing
// nesta fase: SQLite local, login com usuário/senha (bcrypt) no painel admin,
// e API REST com master key (Bearer) para a Papi consumir depois.
//
// O OpenMausBot em si NÃO foi reescrito: ele roda como container
// (imagem oficial ghcr.io/milind-soni/openmausbot, configurável por env).
// O que é Go aqui é só o orquestrador.
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	_ "embed"
	_ "github.com/mattn/go-sqlite3"
	"golang.org/x/crypto/bcrypt"
)

//go:embed panel.html
var panelHTML string

type Config struct {
	Port          string
	DataDir       string
	MasterKey     string
	AdminUser     string
	AdminPassword string
	Image         string
	ContainerPort int
	HostPortStart int
	PublicURLTmpl string // ex: http://localhost:{port} — {port} é substituído
	DockerBin     string

	// OmniRoute — provedor de LLM padrão de cada instância.
	// O OpenMausBot lê o engine OpenAI-compatible destas 3 variáveis
	// (lidas no boot do servidor; ver OMNIROUTE.md):
	//   OPENAI_COMPAT_URL      = OmniRouteBaseURL + "/v1"
	//   OPENAI_COMPAT_API_KEY  = sub-key do tenant (ou chave compartilhada)
	//   OPENAI_COMPAT_MODEL    = OmniRouteModel ("auto" = roteamento inteligente)
	OmniRouteEnabled   bool
	OmniRouteBaseURL   string // raiz do gateway, sem "/v1" — ex: https://ai.ramelseg.com.br
	OmniRouteManageKey string // chave com scope manage — cria 1 sub-key por tenant
	OmniRouteSharedKey string // fallback: 1 chave só para todos os tenants (dev)
	OmniRouteModel     string // modelo padrão no OpenMausBot — "auto" por padrão
}

func envOr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func envInt(k string, def int) int {
	if v := os.Getenv(k); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return def
}

func envBool(k string, def bool) bool {
	if v := os.Getenv(k); v != "" {
		if b, err := strconv.ParseBool(v); err == nil {
			return b
		}
	}
	return def
}

func loadConfig() Config {
	return Config{
		Port:          envOr("PORT", "8000"),
		DataDir:       envOr("DATA_DIR", "./data"),
		MasterKey:     envOr("MASTER_KEY", "dev-master-key-change-me"),
		AdminUser:     envOr("ADMIN_USER", "admin"),
		AdminPassword: envOr("ADMIN_PASSWORD", "admin123"),
		Image:         envOr("OPENMOUSE_IMAGE", "ghcr.io/milind-soni/openmausbot:stable"),
		ContainerPort: envInt("OPENMOUSE_CONTAINER_PORT", 8799),
		HostPortStart: envInt("HOST_PORT_START", 9100),
		PublicURLTmpl: envOr("PUBLIC_URL_TEMPLATE", "http://localhost:{port}"),
		DockerBin:     envOr("DOCKER_BIN", "docker"),

		OmniRouteEnabled:   envBool("OMNIROUTE_ENABLED", true),
		OmniRouteBaseURL:   envOr("OMNIROUTE_BASE_URL", "https://ai.ramelseg.com.br"),
		OmniRouteManageKey: envOr("OMNIROUTE_MANAGE_KEY", ""),
		OmniRouteSharedKey: envOr("OMNIROUTE_SHARED_KEY", ""),
		OmniRouteModel:     envOr("OMNIROUTE_MODEL", "auto"),
	}
}

// ---------------------------------------------------------------------------
// Modelos
// ---------------------------------------------------------------------------

type Instance struct {
	ID             string `json:"id"`
	Tenant         string `json:"tenant"`
	Plan           string `json:"plan"`
	Status         string `json:"status"` // creating | running | paused | error | deleted
	Container      string `json:"container_name"`
	ContainerID    string `json:"container_id,omitempty"`
	HostPort       int    `json:"host_port"`
	Endpoint       string `json:"endpoint"`
	PairingURL     string `json:"pairing_url,omitempty"`
	PairingCode    string `json:"pairing_code,omitempty"`
	PairingNote    string `json:"pairing_note,omitempty"`
	Provider       string `json:"provider,omitempty"`        // "omniroute" quando configurado
	ProviderModel  string `json:"provider_model,omitempty"`  // modelo injetado no container (ex: "auto")
	ProviderStatus string `json:"provider_status,omitempty"` // configured | shared-key | unconfigured | error
	ProviderNote   string `json:"provider_note,omitempty"`
	Error          string `json:"error,omitempty"`
	CreatedAt      string `json:"created_at"`
	UpdatedAt      string `json:"updated_at"`
}

// AccessData é o que a Papi vai repassar ao cliente final depois.
// A API de criação devolve isto junto com a instância.
type AccessData struct {
	Endpoint       string `json:"endpoint"`
	PairingURL     string `json:"pairing_url,omitempty"`
	PairingCode    string `json:"pairing_code,omitempty"`
	PairingNote    string `json:"pairing_note,omitempty"`
	Provider       string `json:"provider,omitempty"`
	ProviderModel  string `json:"provider_model,omitempty"`
	ProviderStatus string `json:"provider_status,omitempty"`
	ProviderNote   string `json:"provider_note,omitempty"`
	HostPort       int    `json:"host_port"`
	Container      string `json:"container_name"`
	Plan           string `json:"plan"`
	Tenant         string `json:"tenant"`
}

type createRequest struct {
	Tenant string `json:"tenant"`
	Plan   string `json:"plan"`
}

var validPlans = map[string]bool{"free": true, "pro": true, "business": true}
var tenantRe = regexp.MustCompile(`^[a-z0-9][a-z0-9\-]{2,40}$`)
var pairURLRe = regexp.MustCompile(`https?://[^\s'"]+/pair#code=[^\s'"]+`)

// ---------------------------------------------------------------------------
// SQLite
// ---------------------------------------------------------------------------

type Store struct {
	db *sql.DB
	mu sync.Mutex
}

func openStore(dataDir string) (*Store, error) {
	if err := os.MkdirAll(dataDir, 0o755); err != nil {
		return nil, err
	}
	db, err := sql.Open("sqlite3", filepath.Join(dataDir, "openmouse-cloud.db"))
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1) // SQLite: uma conexão por vez, sem surpresa.
	s := &Store{db: db}
	if err := s.migrate(); err != nil {
		return nil, err
	}
	return s, nil
}

func (s *Store) migrate() error {
	_, err := s.db.Exec(`
	CREATE TABLE IF NOT EXISTS users (
		username TEXT PRIMARY KEY,
		password_hash TEXT NOT NULL,
		created_at TEXT NOT NULL
	);
	CREATE TABLE IF NOT EXISTS sessions (
		token TEXT PRIMARY KEY,
		username TEXT NOT NULL,
		expires_at INTEGER NOT NULL
	);
	CREATE TABLE IF NOT EXISTS instances (
		id TEXT PRIMARY KEY,
		tenant TEXT NOT NULL,
		plan TEXT NOT NULL,
		status TEXT NOT NULL,
		container_name TEXT NOT NULL,
		container_id TEXT DEFAULT '',
		host_port INTEGER NOT NULL,
		endpoint TEXT NOT NULL,
		pairing_url TEXT DEFAULT '',
		pairing_code TEXT DEFAULT '',
		pairing_note TEXT DEFAULT '',
		error TEXT DEFAULT '',
		created_at TEXT NOT NULL,
		updated_at TEXT NOT NULL
	);
	CREATE TABLE IF NOT EXISTS config (
		key TEXT PRIMARY KEY,
		value TEXT NOT NULL
	);
	CREATE TABLE IF NOT EXISTS omniroute_keys (
		instance_id TEXT PRIMARY KEY,
		key_id TEXT NOT NULL,
		key_value TEXT NOT NULL,
		mode TEXT NOT NULL,
		created_at TEXT NOT NULL
	);
	`)
	if err != nil {
		return err
	}
	// Colunas de provedor na instances (migração para bancos já criados).
	for _, col := range []string{
		"provider TEXT DEFAULT ''",
		"provider_model TEXT DEFAULT ''",
		"provider_status TEXT DEFAULT ''",
		"provider_note TEXT DEFAULT ''",
	} {
		if err := s.ensureColumn("instances", col); err != nil {
			return err
		}
	}
	return nil
}

// ensureColumn adiciona a coluna se ela ainda não existir.
// SQLite não aceita ADD COLUMN IF NOT EXISTS; ignora o erro de duplicata.
func (s *Store) ensureColumn(table, colDef string) error {
	name := strings.Fields(colDef)[0]
	rows, err := s.db.Query("SELECT name FROM pragma_table_info(?)", table)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var n string
		if err := rows.Scan(&n); err != nil {
			return err
		}
		if n == name {
			return nil
		}
	}
	_, err = s.db.Exec("ALTER TABLE " + table + " ADD COLUMN " + colDef)
	return err
}

func (s *Store) ensureAdminUser(username, password string) error {
	var count int
	err := s.db.QueryRow("SELECT COUNT(*) FROM users WHERE username = ?", username).Scan(&count)
	if err != nil {
		return err
	}
	if count > 0 {
		return nil // já existe: não sobrescreve a senha (troca pelo endpoint /api/change-password).
	}
	hash, err := bcrypt.GenerateFromPassword([]byte(password), bcrypt.DefaultCost)
	if err != nil {
		return err
	}
	_, err = s.db.Exec("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
		username, string(hash), time.Now().UTC().Format(time.RFC3339))
	return err
}

func (s *Store) checkUser(username, password string) bool {
	var hash string
	err := s.db.QueryRow("SELECT password_hash FROM users WHERE username = ?", username).Scan(&hash)
	if err != nil {
		return false
	}
	return bcrypt.CompareHashAndPassword([]byte(hash), []byte(password)) == nil
}

func (s *Store) changePassword(username, oldPass, newPass string) error {
	if !s.checkUser(username, oldPass) {
		return fmt.Errorf("senha atual incorreta")
	}
	hash, err := bcrypt.GenerateFromPassword([]byte(newPass), bcrypt.DefaultCost)
	if err != nil {
		return err
	}
	_, err = s.db.Exec("UPDATE users SET password_hash = ? WHERE username = ?", string(hash), username)
	return err
}

func (s *Store) createSession(username string) (string, error) {
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	token := hex.EncodeToString(b)
	exp := time.Now().Add(12 * time.Hour).Unix()
	_, err := s.db.Exec("INSERT INTO sessions (token, username, expires_at) VALUES (?, ?, ?)", token, username, exp)
	return token, err
}

func (s *Store) sessionUser(token string) (string, bool) {
	var username string
	var exp int64
	err := s.db.QueryRow("SELECT username, expires_at FROM sessions WHERE token = ?", token).Scan(&username, &exp)
	if err != nil || time.Now().Unix() > exp {
		return "", false
	}
	return username, true
}

func (s *Store) deleteSession(token string) {
	s.db.Exec("DELETE FROM sessions WHERE token = ?", token)
}

func (s *Store) nextPort(start int) (int, error) {
	var val string
	err := s.db.QueryRow("SELECT value FROM config WHERE key = 'next_port'").Scan(&val)
	next := start
	if err == nil {
		if n, e := strconv.Atoi(val); e == nil && n >= start {
			next = n
		}
	}
	// pula portas já usadas por instâncias ativas
	for {
		var used int
		e := s.db.QueryRow("SELECT COUNT(*) FROM instances WHERE host_port = ? AND status IN ('creating','running','paused','error')", next).Scan(&used)
		if e != nil {
			return 0, e
		}
		if used == 0 {
			break
		}
		next++
	}
	_, err = s.db.Exec("INSERT INTO config (key, value) VALUES ('next_port', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", strconv.Itoa(next+1))
	return next, err
}

func (s *Store) insertInstance(in *Instance) error {
	_, err := s.db.Exec(`INSERT INTO instances
		(id, tenant, plan, status, container_name, container_id, host_port, endpoint, pairing_url, pairing_code, pairing_note, provider, provider_model, provider_status, provider_note, error, created_at, updated_at)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
		in.ID, in.Tenant, in.Plan, in.Status, in.Container, in.ContainerID, in.HostPort, in.Endpoint,
		in.PairingURL, in.PairingCode, in.PairingNote, in.Provider, in.ProviderModel, in.ProviderStatus, in.ProviderNote, in.Error, in.CreatedAt, in.UpdatedAt)
	return err
}

func (s *Store) updateInstance(in *Instance) error {
	in.UpdatedAt = time.Now().UTC().Format(time.RFC3339)
	_, err := s.db.Exec(`UPDATE instances SET status=?, container_id=?, endpoint=?, pairing_url=?, pairing_code=?, pairing_note=?, provider=?, provider_model=?, provider_status=?, provider_note=?, error=?, updated_at=? WHERE id=?`,
		in.Status, in.ContainerID, in.Endpoint, in.PairingURL, in.PairingCode, in.PairingNote, in.Provider, in.ProviderModel, in.ProviderStatus, in.ProviderNote, in.Error, in.UpdatedAt, in.ID)
	return err
}

// saveOmniKey guarda a sub-key do tenant. O valor precisa ficar guardado
// porque ele é devolvido pelo OmniRoute só na criação — sem ele não dá para
// recriar o container depois. Proteja o arquivo do banco (0600, fora do repo).
func (s *Store) saveOmniKey(instanceID, keyID, keyValue, mode string) error {
	_, err := s.db.Exec(`INSERT INTO omniroute_keys (instance_id, key_id, key_value, mode, created_at)
		VALUES (?, ?, ?, ?, ?)
		ON CONFLICT(instance_id) DO UPDATE SET key_id=excluded.key_id, key_value=excluded.key_value, mode=excluded.mode`,
		instanceID, keyID, keyValue, mode, time.Now().UTC().Format(time.RFC3339))
	return err
}

func (s *Store) getOmniKey(instanceID string) (keyID, keyValue, mode string, err error) {
	err = s.db.QueryRow("SELECT key_id, key_value, mode FROM omniroute_keys WHERE instance_id = ?", instanceID).Scan(&keyID, &keyValue, &mode)
	return keyID, keyValue, mode, err
}

func (s *Store) deleteOmniKey(instanceID string) {
	s.db.Exec("DELETE FROM omniroute_keys WHERE instance_id = ?", instanceID)
}

func (s *Store) getInstance(id string) (*Instance, error) {
	row := s.db.QueryRow(`SELECT id, tenant, plan, status, container_name, container_id, host_port, endpoint, pairing_url, pairing_code, pairing_note, provider, provider_model, provider_status, provider_note, error, created_at, updated_at FROM instances WHERE id = ?`, id)
	return scanInstance(row)
}

func (s *Store) listInstances() ([]*Instance, error) {
	rows, err := s.db.Query(`SELECT id, tenant, plan, status, container_name, container_id, host_port, endpoint, pairing_url, pairing_code, pairing_note, provider, provider_model, provider_status, provider_note, error, created_at, updated_at FROM instances ORDER BY created_at DESC`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []*Instance
	for rows.Next() {
		in, err := scanInstance(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, in)
	}
	return out, nil
}

type scanner interface {
	Scan(dest ...any) error
}

func scanInstance(row scanner) (*Instance, error) {
	var in Instance
	err := row.Scan(&in.ID, &in.Tenant, &in.Plan, &in.Status, &in.Container, &in.ContainerID,
		&in.HostPort, &in.Endpoint, &in.PairingURL, &in.PairingCode, &in.PairingNote,
		&in.Provider, &in.ProviderModel, &in.ProviderStatus, &in.ProviderNote, &in.Error,
		&in.CreatedAt, &in.UpdatedAt)
	if err != nil {
		return nil, err
	}
	return &in, nil
}

func newID() string {
	b := make([]byte, 8)
	rand.Read(b)
	return hex.EncodeToString(b)
}

func nowStr() string { return time.Now().UTC().Format(time.RFC3339) }

// ---------------------------------------------------------------------------
// Docker (via CLI, com timeout)
// ---------------------------------------------------------------------------

func dockerRun(ctx context.Context, cfg Config, args ...string) (string, error) {
	c, cancel := context.WithTimeout(ctx, 120*time.Second)
	defer cancel()
	cmd := exec.CommandContext(c, cfg.DockerBin, args...)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return strings.TrimSpace(string(out)), fmt.Errorf("docker %s: %w — %s", strings.Join(args, " "), err, strings.TrimSpace(string(out)))
	}
	return strings.TrimSpace(string(out)), nil
}

func dockerAvailable(ctx context.Context, cfg Config) bool {
	c, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	return exec.CommandContext(c, cfg.DockerBin, "info").Run() == nil
}

// estado real do container no Docker; "" se o container não existir.
func dockerState(ctx context.Context, cfg Config, name string) string {
	c, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	out, err := exec.CommandContext(c, cfg.DockerBin, "inspect", "--format", "{{.State.Status}}", name).Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(out))
}

func publicURL(cfg Config, port int) string {
	return strings.ReplaceAll(cfg.PublicURLTmpl, "{port}", strconv.Itoa(port))
}

func (a *App) refreshStatus(ctx context.Context, in *Instance) {
	if in.Status == "deleted" {
		return
	}
	st := dockerState(ctx, a.cfg, in.Container)
	switch st {
	case "running":
		in.Status = "running"
	case "paused":
		in.Status = "paused"
	case "exited", "dead":
		in.Status = "error"
		if in.Error == "" {
			in.Error = "container parado (estado: " + st + ")"
		}
	case "":
		// container não existe mais no Docker
		if in.Status == "creating" {
			// ainda pode estar subindo; não marca erro aqui
			return
		}
		in.Status = "error"
		in.Error = "container não encontrado no Docker"
	}
}

// ---------------------------------------------------------------------------
// OmniRoute — provedor de LLM padrão de cada instância
// ---------------------------------------------------------------------------
//
// Como o OmniRoute entra (ver ../OMNIROUTE.md para o desenho completo):
//   1. Na criação da instância o orquestrador cria 1 sub-key no OmniRoute
//      (POST /api/keys, com a manage key), com budget e rate limit do plano.
//   2. A sub-key é injetada no container do OpenMausBot por variáveis de
//      ambiente, que o servidor do OpenMausBot lê no boot para o engine
//      OpenAI-compatible embutido:
//        OPENAI_COMPAT_URL     = <OMNIROUTE_BASE_URL>/v1
//        OPENAI_COMPAT_API_KEY = sub-key do tenant
//        OPENAI_COMPAT_MODEL   = OMNIROUTE_MODEL ("auto" por padrão)
//   3. Na remoção da instância a sub-key é revogada (DELETE /api/keys/{id}).
//
// O payload de criação da sub-key segue o cliente do Hermes SaaS
// (hermes_saas/app/core/omniroute.py), que falava com este mesmo gateway.
// Os limites por plano também vêm de lá (app/core/plans.py); o modelo
// "hermes-papi" da lista do Hermes foi retirado — ele não existe no
// OpenMausBot. A sub-key guardada no SQLite nunca é devolvida pela API
// nem escrita em log.

// PlanPolicy é o limite de LLM do plano, aplicado na sub-key do tenant.
type PlanPolicy struct {
	RPM             int
	DailyBudgetUSD  float64
	WeeklyBudgetUSD float64
	AllowedModels   []string // nil = todos os modelos do gateway
}

var planPolicies = map[string]PlanPolicy{
	"free":     {RPM: 10, DailyBudgetUSD: 1, WeeklyBudgetUSD: 5, AllowedModels: []string{"anthropic/claude-haiku-4", "openai/gpt-4o-mini"}},
	"pro":      {RPM: 60, DailyBudgetUSD: 10, WeeklyBudgetUSD: 50, AllowedModels: []string{"anthropic/claude-sonnet-4", "openai/gpt-4o", "google/gemini-2.5-pro"}},
	"business": {RPM: 300, DailyBudgetUSD: 50, WeeklyBudgetUSD: 300, AllowedModels: nil},
}

func planPolicy(plan string) PlanPolicy { return planPolicies[plan] }

// omniRouteInferenceURL é a base OpenAI-compatible do gateway.
func omniRouteInferenceURL(base string) string {
	return strings.TrimSuffix(strings.TrimSpace(base), "/") + "/v1"
}

// buildSubKeyBody monta o corpo do POST /api/keys — mesmo formato do
// cliente do Hermes SaaS. "models": [] = todos os modelos liberados.
func buildSubKeyBody(name, plan string) map[string]any {
	p := planPolicy(plan)
	models := p.AllowedModels
	if models == nil {
		models = []string{}
	}
	return map[string]any{
		"name":                name,
		"rateLimits":          []map[string]any{{"windowSec": 60, "max": p.RPM}},
		"dailyUsageLimitUsd":  p.DailyBudgetUSD,
		"weeklyUsageLimitUsd": p.WeeklyBudgetUSD,
		"quotaWarnAt":         0.8,
		"quotaLimit":          p.DailyBudgetUSD * 1.5,
		"quotaWindow":         "day",
		"models":              models,
	}
}

type omniRouteKey struct {
	ID     string
	Name   string
	RawKey string // devolvido só na criação — guardar no SQLite, nunca logar
}

type omniRouteClient struct {
	base      string
	manageKey string
	http      *http.Client
}

func newOmniRouteClient(base, manageKey string) *omniRouteClient {
	return &omniRouteClient{
		base:      strings.TrimSuffix(strings.TrimSpace(base), "/"),
		manageKey: manageKey,
		http:      &http.Client{Timeout: 30 * time.Second},
	}
}

func (c *omniRouteClient) do(ctx context.Context, method, path string, body any) (int, []byte, error) {
	var rdr io.Reader
	if body != nil {
		b, err := json.Marshal(body)
		if err != nil {
			return 0, nil, err
		}
		rdr = bytes.NewReader(b)
	}
	req, err := http.NewRequestWithContext(ctx, method, c.base+path, rdr)
	if err != nil {
		return 0, nil, err
	}
	req.Header.Set("Authorization", "Bearer "+c.manageKey)
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer resp.Body.Close()
	b, err := io.ReadAll(resp.Body)
	return resp.StatusCode, b, err
}

// ping verifica que o gateway responde e a manage key é válida.
func (c *omniRouteClient) ping(ctx context.Context) bool {
	code, _, err := c.do(ctx, http.MethodGet, "/api/keys", nil)
	return err == nil && code == 200
}

// createSubKey cria a sub-key do tenant e devolve id + segredo.
func (c *omniRouteClient) createSubKey(ctx context.Context, name, plan string) (*omniRouteKey, error) {
	code, b, err := c.do(ctx, http.MethodPost, "/api/keys", buildSubKeyBody(name, plan))
	if err != nil {
		return nil, fmt.Errorf("omniroute: rede: %w", err)
	}
	if code >= 400 {
		return nil, fmt.Errorf("omniroute: POST /api/keys → %d: %s", code, truncate(string(b), 300))
	}
	var data struct {
		ID     string `json:"id"`
		Key    string `json:"key"`
		RawKey string `json:"rawKey"`
	}
	if err := json.Unmarshal(b, &data); err != nil {
		return nil, fmt.Errorf("omniroute: resposta inválida: %w", err)
	}
	raw := data.Key
	if raw == "" {
		raw = data.RawKey
	}
	if data.ID == "" || raw == "" {
		return nil, fmt.Errorf("omniroute: resposta sem id ou chave")
	}
	return &omniRouteKey{ID: data.ID, Name: name, RawKey: raw}, nil
}

// deleteKey revoga a sub-key. Erro aqui não trava a remoção da instância.
func (c *omniRouteClient) deleteKey(ctx context.Context, keyID string) error {
	code, b, err := c.do(ctx, http.MethodDelete, "/api/keys/"+keyID, nil)
	if err != nil {
		return err
	}
	if code >= 400 {
		return fmt.Errorf("DELETE /api/keys/%s → %d: %s", keyID, code, truncate(string(b), 200))
	}
	return nil
}

// usage lê o uso da sub-key: analytics, com fallback para quota
// (mesma ordem do cliente do Hermes SaaS). Devolve o JSON cru do gateway,
// sem inventar campos — quem chama repassa como está.
func (c *omniRouteClient) usage(ctx context.Context, keyID string) (json.RawMessage, error) {
	code, b, err := c.do(ctx, http.MethodGet, "/api/usage/analytics?keyId="+keyID, nil)
	if err == nil && code < 400 {
		return json.RawMessage(b), nil
	}
	code, b, err = c.do(ctx, http.MethodGet, "/api/usage/quota?keyId="+keyID, nil)
	if err != nil {
		return nil, err
	}
	if code >= 400 {
		return nil, fmt.Errorf("usage → %d: %s", code, truncate(string(b), 200))
	}
	return json.RawMessage(b), nil
}

// providerConfig é o que vai para dentro do container da instância.
type providerConfig struct {
	Mode   string // managed | shared | none
	Key    string // sub-key do tenant ou chave compartilhada (nunca logar)
	KeyID  string // id da sub-key no OmniRoute (só no modo managed)
	Status string // configured | shared-key | unconfigured
	Note   string
}

// providerEnvArgs devolve os -e do docker run que injetam o OmniRoute
// como provedor padrão do OpenMausBot. Sem chave, devolve lista vazia
// (o container sobe sem provedor — o bot fica sem modelo até configurar).
func providerEnvArgs(cfg Config, prov *providerConfig) []string {
	if prov == nil || prov.Key == "" {
		return nil
	}
	return []string{
		"-e", "OPENAI_COMPAT_URL=" + omniRouteInferenceURL(cfg.OmniRouteBaseURL),
		"-e", "OPENAI_COMPAT_API_KEY=" + prov.Key,
		"-e", "OPENAI_COMPAT_MODEL=" + cfg.OmniRouteModel,
	}
}

// provisionProvider resolve o provedor da instância antes de subir o
// container. Ordem: sub-key por tenant (manage key) → chave compartilhada
// (dev) → sem provedor (a instância sobe, mas o bot fica sem modelo).
func (a *App) provisionProvider(ctx context.Context, in *Instance) (*providerConfig, error) {
	cfg := a.cfg
	if !cfg.OmniRouteEnabled || strings.TrimSpace(cfg.OmniRouteBaseURL) == "" {
		return &providerConfig{Mode: "none", Status: "unconfigured",
			Note: "OmniRoute desativado (OMNIROUTE_ENABLED=0 ou OMNIROUTE_BASE_URL vazio) — o bot nasce sem provedor; configure um modelo em Settings → Connections → Model providers dentro da instância."}, nil
	}
	if cfg.OmniRouteManageKey != "" {
		cli := newOmniRouteClient(cfg.OmniRouteBaseURL, cfg.OmniRouteManageKey)
		name := "omc-" + in.Tenant + "-" + in.Plan
		key, err := cli.createSubKey(ctx, name, in.Plan)
		if err != nil {
			return nil, fmt.Errorf("não consegui criar a sub-key no OmniRoute: %w — confira OMNIROUTE_BASE_URL e OMNIROUTE_MANAGE_KEY", err)
		}
		if err := a.store.saveOmniKey(in.ID, key.ID, key.RawKey, "managed"); err != nil {
			// A sub-key foi criada mas não consegui guardar: revoga para
			// não deixar chave órfã no gateway.
			cli.deleteKey(ctx, key.ID)
			return nil, fmt.Errorf("não consegui guardar a sub-key no SQLite: %w", err)
		}
		return &providerConfig{Mode: "managed", Key: key.RawKey, KeyID: key.ID, Status: "configured",
			Note: "Provedor padrão: OmniRoute (" + omniRouteInferenceURL(cfg.OmniRouteBaseURL) + "), modelo " + cfg.OmniRouteModel + ", sub-key própria do tenant com budget do plano " + in.Plan + "."}, nil
	}
	if cfg.OmniRouteSharedKey != "" {
		return &providerConfig{Mode: "shared", Key: cfg.OmniRouteSharedKey, Status: "shared-key",
			Note: "Provedor padrão: OmniRoute (" + omniRouteInferenceURL(cfg.OmniRouteBaseURL) + "), modelo " + cfg.OmniRouteModel + ", com a chave compartilhada OMNIROUTE_SHARED_KEY (modo dev — todos os tenants usam a mesma chave, sem budget por tenant)."}, nil
	}
	return &providerConfig{Mode: "none", Status: "unconfigured",
		Note: "OmniRoute sem chave (nem OMNIROUTE_MANAGE_KEY nem OMNIROUTE_SHARED_KEY) — o bot nasce sem provedor; configure um modelo em Settings → Connections → Model providers dentro da instância."}, nil
}

// revokeProviderKey revoga a sub-key do tenant no OmniRoute (best-effort).
func (a *App) revokeProviderKey(ctx context.Context, instanceID string) {
	keyID, _, mode, err := a.store.getOmniKey(instanceID)
	if err != nil || mode != "managed" || keyID == "" {
		return
	}
	if a.cfg.OmniRouteManageKey == "" {
		return
	}
	cli := newOmniRouteClient(a.cfg.OmniRouteBaseURL, a.cfg.OmniRouteManageKey)
	if err := cli.deleteKey(ctx, keyID); err != nil {
		log.Printf("AVISO: não consegui revogar a sub-key %s do OmniRoute (instância %s): %v", keyID, instanceID, err)
	}
	a.store.deleteOmniKey(instanceID)
}

// ---------------------------------------------------------------------------
// App / HTTP
// ---------------------------------------------------------------------------

type App struct {
	cfg   Config
	store *Store
}

func writeJSON(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	json.NewEncoder(w).Encode(v)
}

func writeErr(w http.ResponseWriter, code int, msg string) {
	writeJSON(w, code, map[string]string{"error": msg})
}

// auth aceita Bearer master key (API/Papi) OU sessão do painel (cookie).
func (a *App) authed(r *http.Request) (string, bool) {
	if h := r.Header.Get("Authorization"); strings.HasPrefix(h, "Bearer ") {
		if strings.TrimPrefix(h, "Bearer ") == a.cfg.MasterKey {
			return "api", true
		}
	}
	if c, err := r.Cookie("omc_session"); err == nil {
		if u, ok := a.store.sessionUser(c.Value); ok {
			return u, true
		}
	}
	return "", false
}

func (a *App) requireAuth(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if _, ok := a.authed(r); !ok {
			writeErr(w, http.StatusUnauthorized, "não autorizado — use Bearer master key ou faça login no painel")
			return
		}
		next(w, r)
	}
}

func (a *App) handleHealth(w http.ResponseWriter, r *http.Request) {
	omni := map[string]any{
		"enabled":               a.cfg.OmniRouteEnabled,
		"base_url":              a.cfg.OmniRouteBaseURL,
		"model":                 a.cfg.OmniRouteModel,
		"manage_key_configured": a.cfg.OmniRouteManageKey != "",
		"shared_key_configured": a.cfg.OmniRouteSharedKey != "",
		"reachable":             nil,
	}
	// Alcance do gateway, sem expor chave nenhuma. Só quando há credencial
	// para testar; sem ela, fica null ("não verificado").
	if a.cfg.OmniRouteEnabled && a.cfg.OmniRouteBaseURL != "" {
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		if a.cfg.OmniRouteManageKey != "" {
			ok := newOmniRouteClient(a.cfg.OmniRouteBaseURL, a.cfg.OmniRouteManageKey).ping(ctx)
			omni["reachable"] = ok
		} else if a.cfg.OmniRouteSharedKey != "" {
			req, err := http.NewRequestWithContext(ctx, http.MethodGet, omniRouteInferenceURL(a.cfg.OmniRouteBaseURL)+"/models", nil)
			if err == nil {
				req.Header.Set("Authorization", "Bearer "+a.cfg.OmniRouteSharedKey)
				resp, err := http.DefaultClient.Do(req)
				if err == nil {
					resp.Body.Close()
					omni["reachable"] = resp.StatusCode == 200
				}
			}
		}
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"status":           "ok",
		"service":          "openmouse-cloud-orchestrator",
		"docker_available": dockerAvailable(r.Context(), a.cfg),
		"image":            a.cfg.Image,
		"omniroute":        omni,
		"time":             nowStr(),
	})
}

func (a *App) handleMe(w http.ResponseWriter, r *http.Request) {
	u, ok := a.authed(r)
	if !ok {
		writeErr(w, http.StatusUnauthorized, "não logado")
		return
	}
	writeJSON(w, http.StatusOK, map[string]string{"user": u})
}

func (a *App) handleLogin(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeErr(w, http.StatusMethodNotAllowed, "use POST")
		return
	}
	var body struct {
		Username string `json:"username"`
		Password string `json:"password"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		writeErr(w, http.StatusBadRequest, "JSON inválido")
		return
	}
	if !a.store.checkUser(body.Username, body.Password) {
		writeErr(w, http.StatusUnauthorized, "usuário ou senha inválidos")
		return
	}
	token, err := a.store.createSession(body.Username)
	if err != nil {
		writeErr(w, http.StatusInternalServerError, "não consegui criar a sessão")
		return
	}
	http.SetCookie(w, &http.Cookie{
		Name: "omc_session", Value: token, Path: "/", HttpOnly: true,
		SameSite: http.SameSiteLaxMode, MaxAge: 12 * 3600,
	})
	writeJSON(w, http.StatusOK, map[string]string{"user": body.Username})
}

func (a *App) handleLogout(w http.ResponseWriter, r *http.Request) {
	if c, err := r.Cookie("omc_session"); err == nil {
		a.store.deleteSession(c.Value)
	}
	http.SetCookie(w, &http.Cookie{Name: "omc_session", Value: "", Path: "/", MaxAge: -1})
	writeJSON(w, http.StatusOK, map[string]string{"status": "logged out"})
}

func (a *App) handleChangePassword(w http.ResponseWriter, r *http.Request) {
	u, ok := a.authed(r)
	if !ok || u == "api" {
		writeErr(w, http.StatusUnauthorized, "faça login no painel para trocar a senha")
		return
	}
	var body struct {
		OldPassword string `json:"old_password"`
		NewPassword string `json:"new_password"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil || len(body.NewPassword) < 8 {
		writeErr(w, http.StatusBadRequest, "senha nova precisa ter ao menos 8 caracteres")
		return
	}
	if err := a.store.changePassword(u, body.OldPassword, body.NewPassword); err != nil {
		writeErr(w, http.StatusUnauthorized, err.Error())
		return
	}
	writeJSON(w, http.StatusOK, map[string]string{"status": "senha alterada"})
}

func (a *App) handleListInstances(w http.ResponseWriter, r *http.Request) {
	list, err := a.store.listInstances()
	if err != nil {
		writeErr(w, http.StatusInternalServerError, err.Error())
		return
	}
	for _, in := range list {
		a.refreshStatus(r.Context(), in)
		a.store.updateInstance(in)
	}
	if list == nil {
		list = []*Instance{}
	}
	writeJSON(w, http.StatusOK, map[string]any{"instances": list, "count": len(list)})
}

func (a *App) handleGetInstance(w http.ResponseWriter, r *http.Request, id string) {
	in, err := a.store.getInstance(id)
	if err != nil {
		writeErr(w, http.StatusNotFound, "instância não encontrada")
		return
	}
	a.refreshStatus(r.Context(), in)
	a.store.updateInstance(in)
	writeJSON(w, http.StatusOK, in)
}

func (a *App) handleUsage(w http.ResponseWriter, r *http.Request, id string) {
	if _, err := a.store.getInstance(id); err != nil {
		writeErr(w, http.StatusNotFound, "instância não encontrada")
		return
	}
	// Com sub-key gerenciada, o uso vem do OmniRoute (o OpenMausBot não
	// expõe uso por API pública documentada). Sem sub-key, nada a mostrar.
	if keyID, _, mode, err := a.store.getOmniKey(id); err == nil && mode == "managed" && keyID != "" && a.cfg.OmniRouteManageKey != "" {
		cli := newOmniRouteClient(a.cfg.OmniRouteBaseURL, a.cfg.OmniRouteManageKey)
		if raw, err := cli.usage(r.Context(), keyID); err == nil {
			writeJSON(w, http.StatusOK, map[string]any{
				"instance_id": id,
				"provider":    "omniroute",
				"usage":       raw,
			})
			return
		} else {
			writeJSON(w, http.StatusOK, map[string]any{
				"instance_id": id,
				"provider":    "omniroute",
				"usage":       nil,
				"note":        "não consegui ler o uso no OmniRoute: " + err.Error(),
			})
			return
		}
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"instance_id": id,
		"usage":       nil,
		"note":        "uso por instância ainda não é exposto pelo OpenMausBot via API — ver o ledger de uso dentro do container (/data/.openmausbot). Com sub-key gerenciada do OmniRoute, o uso aparece aqui.",
	})
}

func (a *App) handleCreateInstance(w http.ResponseWriter, r *http.Request) {
	var req createRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeErr(w, http.StatusBadRequest, "JSON inválido")
		return
	}
	req.Tenant = strings.ToLower(strings.TrimSpace(req.Tenant))
	if !tenantRe.MatchString(req.Tenant) {
		writeErr(w, http.StatusBadRequest, "tenant inválido — use só letras minúsculas, números e hífen (3 a 41 caracteres)")
		return
	}
	if !validPlans[req.Plan] {
		writeErr(w, http.StatusBadRequest, "plano inválido — use free, pro ou business")
		return
	}
	if !dockerAvailable(r.Context(), a.cfg) {
		writeErr(w, http.StatusServiceUnavailable, "Docker não está disponível nesta máquina — não dá para subir o container da instância")
		return
	}

	a.store.mu.Lock()
	defer a.store.mu.Unlock()

	port, err := a.store.nextPort(a.cfg.HostPortStart)
	if err != nil {
		writeErr(w, http.StatusInternalServerError, err.Error())
		return
	}
	id := newID()
	name := "omc-" + id
	endpoint := publicURL(a.cfg, port)
	in := &Instance{
		ID: id, Tenant: req.Tenant, Plan: req.Plan, Status: "creating",
		Container: name, HostPort: port, Endpoint: endpoint,
		PairingNote: "URL de pareamento gerada após o container subir (comando 'openmausbot pair' dentro do container).",
		CreatedAt:   nowStr(), UpdatedAt: nowStr(),
	}
	if err := a.store.insertInstance(in); err != nil {
		writeErr(w, http.StatusInternalServerError, err.Error())
		return
	}

	// Provedor padrão: cria a sub-key do tenant no OmniRoute ANTES de subir
	// o container, para injetá-la nas variáveis de ambiente dele. Se a
	// sub-key falhar, a instância fica em erro — um bot sem modelo não é
	// o produto — e nada é cobrado de ninguém.
	prov, err := a.provisionProvider(r.Context(), in)
	if err != nil {
		in.Status = "error"
		in.Error = err.Error()
		in.ProviderStatus = "error"
		in.ProviderNote = err.Error()
		a.store.updateInstance(in)
		writeJSON(w, http.StatusBadGateway, map[string]any{"instance": in, "error": in.Error})
		return
	}
	if prov.Key != "" {
		// Só há provedor de verdade quando uma chave foi injetada.
		in.Provider = "omniroute"
		in.ProviderModel = a.cfg.OmniRouteModel
	}
	in.ProviderStatus = prov.Status
	in.ProviderNote = prov.Note
	a.store.updateInstance(in)

	// Sobe o container. O servidor do OpenMausBot só escuta em loopback
	// dentro do container; OMB_LAN=1 faz ele responder a IPs privados
	// (o IP do Docker é privado), então o mapeamento de porta funciona.
	// As variáveis OPENAI_COMPAT_* injetam o OmniRoute como provedor
	// padrão do engine OpenAI-compatible do OpenMausBot (ver OMNIROUTE.md).
	args := []string{"run", "-d", "--name", name, "--init", "--shm-size", "512m",
		"--restart", "unless-stopped",
		"-e", "OMB_LAN=1",
		"-e", "OMB_PUBLIC_URL=" + endpoint,
		"-e", "OMB_SERVER_NAME=" + req.Tenant,
	}
	args = append(args, providerEnvArgs(a.cfg, prov)...)
	args = append(args,
		"-p", fmt.Sprintf("127.0.0.1:%d:%d", port, a.cfg.ContainerPort),
		"-v", name+"-data:/data",
		a.cfg.Image,
	)
	out, err := dockerRun(r.Context(), a.cfg, args...)
	if err != nil {
		// Rollback como no Hermes SaaS: container não subiu, a sub-key
		// criada não serve para nada — revoga para não deixar órfã.
		if prov.Mode == "managed" {
			a.revokeProviderKey(r.Context(), in.ID)
		}
		in.Status = "error"
		in.Error = "falha ao subir o container: " + err.Error()
		a.store.updateInstance(in)
		writeJSON(w, http.StatusBadGateway, map[string]any{"instance": in, "error": in.Error})
		return
	}
	in.ContainerID = out

	// Espera o harness responder em /api/health (primeira subida pode demorar).
	healthy := false
	healthURL := fmt.Sprintf("http://127.0.0.1:%d/api/health", port)
	for i := 0; i < 60; i++ {
		time.Sleep(2 * time.Second)
		c, cancel := context.WithTimeout(r.Context(), 3*time.Second)
		resp, err := http.Get(healthURL)
		_ = c
		cancel()
		if err == nil && resp != nil {
			resp.Body.Close()
			if resp.StatusCode == 200 {
				healthy = true
				break
			}
		}
		if dockerState(r.Context(), a.cfg, name) == "exited" {
			break
		}
	}
	if !healthy {
		in.Status = "error"
		in.Error = "container subiu mas o harness não respondeu em /api/health em ~2 minutos — veja os logs com: docker logs " + name
		a.store.updateInstance(in)
		writeJSON(w, http.StatusOK, map[string]any{"instance": in, "access": accessOf(in), "warning": in.Error})
		return
	}

	// Pareamento: o OpenMausBot imprime código + link + QR.
	in.Status = "running"
	if pairOut, err := dockerRun(r.Context(), a.cfg, "exec", name, "openmausbot", "pair"); err == nil {
		if m := pairURLRe.FindString(pairOut); m != "" {
			in.PairingURL = m
			if idx := strings.Index(pairOut, "code="); idx >= 0 {
				code := pairOut[idx+5:]
				code = strings.Fields(code)[0]
				in.PairingCode = strings.Trim(code, "\"'")
			}
			in.PairingNote = "Abra este link no app OpenMausBot (＋ → Connect to a server) ou no navegador."
		} else {
			in.PairingNote = "O comando 'openmausbot pair' rodou, mas não retornou um link /pair#code= — rode 'docker exec " + name + " openmausbot pair' e confira. Saída: " + truncate(pairOut, 300)
		}
	} else {
		in.PairingNote = "Não consegui gerar o pareamento automaticamente (" + err.Error() + ") — rode 'docker exec " + name + " openmausbot pair'."
	}
	a.store.updateInstance(in)
	writeJSON(w, http.StatusCreated, map[string]any{"instance": in, "access": accessOf(in)})
}

func accessOf(in *Instance) AccessData {
	return AccessData{
		Endpoint: in.Endpoint, PairingURL: in.PairingURL, PairingCode: in.PairingCode,
		PairingNote: in.PairingNote, Provider: in.Provider, ProviderModel: in.ProviderModel,
		ProviderStatus: in.ProviderStatus, ProviderNote: in.ProviderNote,
		HostPort: in.HostPort, Container: in.Container,
		Plan: in.Plan, Tenant: in.Tenant,
	}
}

func truncate(s string, n int) string {
	if len(s) > n {
		return s[:n] + "…"
	}
	return s
}

func (a *App) handlePauseResumeInstance(w http.ResponseWriter, r *http.Request, id, dockerCmd, verb, status string) {
	a.store.mu.Lock()
	defer a.store.mu.Unlock()
	in, err := a.store.getInstance(id)
	if err != nil {
		writeErr(w, http.StatusNotFound, "instância não encontrada")
		return
	}
	if _, err := dockerRun(r.Context(), a.cfg, dockerCmd, in.Container); err != nil {
		writeErr(w, http.StatusBadGateway, "não consegui "+verb+": "+err.Error())
		return
	}
	in.Status = status
	a.store.updateInstance(in)
	writeJSON(w, http.StatusOK, in)
}

func (a *App) handlePauseInstance(w http.ResponseWriter, r *http.Request, id string) {
	a.handlePauseResumeInstance(w, r, id, "pause", "pausar", "paused")
}

func (a *App) handleResumeInstance(w http.ResponseWriter, r *http.Request, id string) {
	a.handlePauseResumeInstance(w, r, id, "unpause", "retomar", "running")
}

func (a *App) handleDeleteInstance(w http.ResponseWriter, r *http.Request, id string) {
	a.store.mu.Lock()
	defer a.store.mu.Unlock()
	in, err := a.store.getInstance(id)
	if err != nil {
		writeErr(w, http.StatusNotFound, "instância não encontrada")
		return
	}
	// Remove o container e o volume de dados (exclusão de verdade).
	dockerRun(r.Context(), a.cfg, "rm", "-f", in.Container)
	dockerRun(r.Context(), a.cfg, "volume", "rm", in.Container+"-data")
	// Revoga a sub-key do tenant no OmniRoute (best-effort; não trava a
	// remoção se o gateway estiver fora do ar — o erro vai para o log).
	a.revokeProviderKey(r.Context(), in.ID)
	in.Status = "deleted"
	in.ContainerID = ""
	a.store.updateInstance(in)
	writeJSON(w, http.StatusOK, in)
}

// ---------------------------------------------------------------------------
// Rotas
// ---------------------------------------------------------------------------

func (a *App) routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/health", a.handleHealth)
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/" {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write([]byte(panelHTML))
	})
	mux.HandleFunc("/api/login", a.handleLogin)
	mux.HandleFunc("/api/logout", a.handleLogout)
	mux.HandleFunc("/api/me", a.handleMe)
	mux.HandleFunc("/api/change-password", a.handleChangePassword)

	mux.HandleFunc("/v1/instances", a.requireAuth(func(w http.ResponseWriter, r *http.Request) {
		switch r.Method {
		case http.MethodGet:
			a.handleListInstances(w, r)
		case http.MethodPost:
			a.handleCreateInstance(w, r)
		default:
			writeErr(w, http.StatusMethodNotAllowed, "método não suportado")
		}
	}))
	mux.HandleFunc("/v1/instances/", a.requireAuth(func(w http.ResponseWriter, r *http.Request) {
		rest := strings.TrimPrefix(r.URL.Path, "/v1/instances/")
		parts := strings.Split(strings.Trim(rest, "/"), "/")
		id := parts[0]
		if len(parts) == 1 {
			switch r.Method {
			case http.MethodGet:
				a.handleGetInstance(w, r, id)
			case http.MethodDelete:
				a.handleDeleteInstance(w, r, id)
			default:
				writeErr(w, http.StatusMethodNotAllowed, "método não suportado")
			}
			return
		}
		if len(parts) == 2 && r.Method == http.MethodPost {
			switch parts[1] {
			case "pause":
				a.handlePauseInstance(w, r, id)
			case "resume":
				a.handleResumeInstance(w, r, id)
			default:
				writeErr(w, http.StatusNotFound, "ação desconhecida")
			}
			return
		}
		if len(parts) == 2 && parts[1] == "usage" && r.Method == http.MethodGet {
			a.handleUsage(w, r, id)
			return
		}
		writeErr(w, http.StatusNotFound, "rota desconhecida")
	}))
	return mux
}

func main() {
	cfg := loadConfig()
	if cfg.MasterKey == "dev-master-key-change-me" {
		log.Println("AVISO: usando MASTER_KEY padrão de desenvolvimento — defina MASTER_KEY em produção.")
	}
	store, err := openStore(cfg.DataDir)
	if err != nil {
		log.Fatalf("não consegui abrir o SQLite: %v", err)
	}
	if err := store.ensureAdminUser(cfg.AdminUser, cfg.AdminPassword); err != nil {
		log.Fatalf("não consegui criar o usuário admin: %v", err)
	}
	app := &App{cfg: cfg, store: store}
	log.Printf("OpenMausBot Cloud — orquestrador em Go na porta %s", cfg.Port)
	log.Printf("Imagem OpenMausBot: %s | SQLite: %s/openmouse-cloud.db | admin: %s", cfg.Image, cfg.DataDir, cfg.AdminUser)
	omniMode := "desativado"
	if cfg.OmniRouteEnabled && cfg.OmniRouteBaseURL != "" {
		switch {
		case cfg.OmniRouteManageKey != "":
			omniMode = "sub-key por tenant"
		case cfg.OmniRouteSharedKey != "":
			omniMode = "chave compartilhada (dev)"
		default:
			omniMode = "sem chave — instâncias nascem sem provedor"
		}
	}
	log.Printf("OmniRoute: %s | base: %s | modelo: %s", omniMode, cfg.OmniRouteBaseURL, cfg.OmniRouteModel)
	log.Printf("Painel: http://localhost:%s/ | API: http://localhost:%s/v1/instances", cfg.Port, cfg.Port)
	if err := http.ListenAndServe(":"+cfg.Port, app.routes()); err != nil {
		log.Fatal(err)
	}
}
