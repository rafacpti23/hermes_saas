package main

import (
	"crypto/rand"
	"encoding/base32"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"
)

// config é tudo o que o gateway precisa. Os nomes seguem o padrão OMB_* do
// OpenMausBot (ver openmausbot-notas.md); nada aqui é segredo.
type config struct {
	addr      string // ex.: :8080
	upstream  string // harness Node, ex.: http://127.0.0.1:8799
	publicURL string // URL pública usada nos links de pareamento
	pairTTL   time.Duration
}

func configFromEnv() config {
	ttl := 10 * time.Minute
	if v := os.Getenv("OMB_PAIR_TTL"); v != "" {
		if d, err := time.ParseDuration(v); err == nil && d > 0 {
			ttl = d
		}
	}
	return config{
		addr:      envOr("OMB_GATEWAY_ADDR", ":8080"),
		upstream:  envOr("OMB_UPSTREAM", "http://127.0.0.1:8799"),
		publicURL: strings.TrimSuffix(envOr("OMB_PUBLIC_URL", "http://localhost:8080"), "/"),
		pairTTL:   ttl,
	}
}

func envOr(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

// pairing é um código de pareamento de uso único com expiração — o mesmo
// contrato que o `openmausbot pair` imprime ("works once, until <hora>",
// server/cli-pairing.ts). O formato do código aqui (8 caracteres base32 em
// dois grupos) é do protótipo: o formato exato do upstream NÃO foi verificado
// no código lido.
type pairing struct {
	ID        string    `json:"id"`
	Code      string    `json:"code"`
	ExpiresAt time.Time `json:"expiresAt"`
	Link      string    `json:"link"`
	ChatOnly  bool      `json:"chatOnly"`
	used      bool
}

type pairingStore struct {
	mu     sync.Mutex
	items  map[string]*pairing // por id
	byCode map[string]*pairing
	ttl    time.Duration
}

func newPairingStore(ttl time.Duration) *pairingStore {
	return &pairingStore{items: map[string]*pairing{}, byCode: map[string]*pairing{}, ttl: ttl}
}

func mintCode() (string, error) {
	var b [5]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", err
	}
	// 5 bytes -> 8 chars base32 sem padding; ex.: 7Q2K9M4P.
	s := base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(b[:])
	return s[:4] + "-" + s[4:], nil
}

func (s *pairingStore) mint(publicURL string, chatOnly bool) (*pairing, error) {
	code, err := mintCode()
	if err != nil {
		return nil, err
	}
	id, err := mintCode()
	if err != nil {
		return nil, err
	}
	p := &pairing{
		ID:        "pair-" + strings.ToLower(strings.ReplaceAll(id, "-", "")),
		Code:      code,
		ExpiresAt: time.Now().Add(s.ttl),
		// Formato do link confirmado nos docs do upstream:
		// https://<DOMÍNIO>/pair#code=…
		Link:     publicURL + "/pair#code=" + code,
		ChatOnly: chatOnly,
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.items[p.ID] = p
	s.byCode[p.Code] = p
	return p, nil
}

// redeem consome o código uma única vez. Segunda tentativa -> erro.
func (s *pairingStore) redeem(code string) (*pairing, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	p, ok := s.byCode[code]
	if !ok {
		return nil, fmt.Errorf("no such pairing code")
	}
	if p.used {
		return nil, fmt.Errorf("pairing code already used")
	}
	if time.Now().After(p.ExpiresAt) {
		return nil, fmt.Errorf("pairing code expired")
	}
	p.used = true
	return p, nil
}

func (s *pairingStore) list() []*pairing {
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now()
	out := []*pairing{}
	for _, p := range s.items {
		if p.used || now.After(p.ExpiresAt) {
			continue
		}
		out = append(out, p)
	}
	return out
}

func (s *pairingStore) cancel(id string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	p, ok := s.items[id]
	if !ok {
		return false
	}
	delete(s.byCode, p.Code)
	delete(s.items, id)
	return true
}

// gateway é a camada de borda: handlers locais + reverse proxy para o harness.
type gateway struct {
	cfg        config
	pairings   *pairingStore
	proxy      *httputil.ReverseProxy
	upstreamOK func() bool // sonda leve; em produção, trocar por healthcheck real
}

func newGateway(cfg config) (*gateway, error) {
	target, err := url.Parse(cfg.upstream)
	if err != nil {
		return nil, fmt.Errorf("OMB_UPSTREAM inválido: %w", err)
	}
	proxy := httputil.NewSingleHostReverseProxy(target)
	proxy.ErrorHandler = func(w http.ResponseWriter, r *http.Request, err error) {
		writeJSON(w, http.StatusBadGateway, map[string]string{"error": "upstream unavailable"})
	}
	g := &gateway{cfg: cfg, pairings: newPairingStore(cfg.pairTTL), proxy: proxy}
	g.upstreamOK = func() bool {
		client := &http.Client{Timeout: 2 * time.Second}
		resp, err := client.Get(cfg.upstream + "/api/health")
		if err != nil {
			return false
		}
		defer resp.Body.Close()
		return resp.StatusCode == http.StatusOK
	}
	return g, nil
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

// handler monta as rotas. A ordem importa: o que o gateway atende localmente
// vem antes do proxy genérico.
func (g *gateway) handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/health", g.handleHealth)
	mux.HandleFunc("GET /pair", g.handlePairPage)
	mux.HandleFunc("POST /api/auth/pairing", g.handlePairMint)
	mux.HandleFunc("GET /api/auth/pairing", g.handlePairList)
	mux.HandleFunc("DELETE /api/auth/pairing/{id}", g.handlePairCancel)
	mux.HandleFunc("POST /api/auth/pairing/redeem", g.handlePairRedeem)
	mux.HandleFunc("GET /api/events", g.handleEvents)
	mux.HandleFunc("/", g.handleProxy) // todo o resto vai para o harness Node
	return logMiddleware(mux)
}

func logMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		next.ServeHTTP(w, r)
		log.Printf("%s %s %s", r.Method, r.URL.Path, time.Since(start).Round(time.Millisecond))
	})
}

// handleHealth reproduz exatamente o contrato do upstream
// (server/index.ts L26531-26533): GET /api/health sem autenticação devolve
// {"app":"openmausbot"}. É o que o healthcheck do Docker procura
// (grep -q openmausbot) e o que a sonda do gateway usa.
func (g *gateway) handleHealth(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"app": "openmausbot"})
}

func (g *gateway) handlePairPage(w http.ResponseWriter, r *http.Request) {
	// O link real usa fragmento (#code=…), que o navegador NÃO envia ao
	// servidor: a página lê o fragmento em JS. Sem código na query, mostra
	// a página de pareamento genérica.
	code := r.URL.Query().Get("code")
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	fmt.Fprintf(w, `<!doctype html><title>Pair — OpenMausBot (gateway Go, protótipo)</title>
<h1>OpenMausBot — pareamento</h1>
<p>Cole este link no app desktop em <b>＋ → Connect to a server</b>.</p>
<p id="link">%s</p>
<script>document.getElementById('link').textContent = location.href;</script>
<p>Código na URL: <code>%s</code></p>
`, g.cfg.publicURL+"/pair", code)
}

// handlePairMint cria um código de uso único. Corpo opcional:
// {"chatOnly": true} para parear só chat+aprovações (como `pair --phone`).
func (g *gateway) handlePairMint(w http.ResponseWriter, r *http.Request) {
	var body struct {
		ChatOnly bool `json:"chatOnly"`
	}
	_ = json.NewDecoder(r.Body).Decode(&body)
	p, err := g.pairings.mint(g.cfg.publicURL, body.ChatOnly)
	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]string{"error": "could not mint pairing code"})
		return
	}
	writeJSON(w, http.StatusOK, p)
}

func (g *gateway) handlePairList(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{
		"pairings":  g.pairings.list(),
		"publicUrl": g.cfg.publicURL,
	})
}

func (g *gateway) handlePairCancel(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if !g.pairings.cancel(id) {
		writeJSON(w, http.StatusNotFound, map[string]string{"error": "no such pairing code"})
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}

// handlePairRedeem consome o código e devolve uma sessão opaca. No upstream o
// resgate é mais complexo (sessões com cookie, PKCE, códigos member/extension,
// expiração e revogação por dispositivo — server/index.ts, rotas /api/auth/*).
// Aqui o objetivo é provar o invariante "uso único + expiração", não replicar
// o auth inteiro.
func (g *gateway) handlePairRedeem(w http.ResponseWriter, r *http.Request) {
	var body struct {
		Code string `json:"code"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Code == "" {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": "code is required"})
		return
	}
	p, err := g.pairings.redeem(body.Code)
	if err != nil {
		writeJSON(w, http.StatusGone, map[string]string{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"ok": true, "session": "sess-" + p.ID, "expiresAt": p.ExpiresAt, "chatOnly": p.ChatOnly,
	})
}

// handleEvents é o stream SSE do app (GET /api/events no upstream). Com o
// harness no ar, o stream é repassado byte a byte — o gateway NÃO interpreta
// os frames (hello/resume/replay ficam com o Node). Sem upstream, emite um
// frame hello de demonstração no mesmo formato do upstream
// (server/index.ts L30501: {"kind":"hello","cursor":"<STREAM_ID>:<seq>","resumed":bool})
// e um comentário de keepalive, para provar que o Go sustenta SSE.
func (g *gateway) handleEvents(w http.ResponseWriter, r *http.Request) {
	if g.upstreamOK() {
		g.proxy.ServeHTTP(w, r)
		return
	}
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	w.Header().Set("Connection", "keep-alive")
	flusher, ok := w.(http.Flusher)
	if !ok {
		writeJSON(w, http.StatusInternalServerError, map[string]string{"error": "streaming unsupported"})
		return
	}
	fmt.Fprintf(w, "event: hello\ndata: {\"kind\":\"hello\",\"cursor\":\"demo:0\",\"resumed\":false}\n\n")
	flusher.Flush()
	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-r.Context().Done():
			return
		case <-ticker.C:
			fmt.Fprintf(w, ": keepalive\n\n")
			flusher.Flush()
		}
	}
}

// handleProxy repassa tudo o mais ao harness Node, preservando método, corpo
// e headers (o ReverseProxy padrão já preenche X-Forwarded-For/Proto).
func (g *gateway) handleProxy(w http.ResponseWriter, r *http.Request) {
	g.proxy.ServeHTTP(w, r)
}
