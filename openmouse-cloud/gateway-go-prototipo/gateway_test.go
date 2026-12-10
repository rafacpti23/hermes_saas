package main

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func testGateway(t *testing.T, upstream string) *gateway {
	t.Helper()
	cfg := config{addr: ":0", upstream: upstream, publicURL: "http://localhost:8080", pairTTL: 10 * time.Minute}
	gw, err := newGateway(cfg)
	if err != nil {
		t.Fatalf("newGateway: %v", err)
	}
	return gw
}

// O contrato exato do upstream (server/index.ts L26531-26533): GET /api/health
// sem autenticação devolve {"app":"openmausbot"}.
func TestHealth_ExactBody(t *testing.T) {
	gw := testGateway(t, "http://127.0.0.1:9") // upstream inalcançável de propósito
	rec := httptest.NewRecorder()
	gw.handler().ServeHTTP(rec, httptest.NewRequest("GET", "/api/health", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200", rec.Code)
	}
	if got := strings.TrimSpace(rec.Body.String()); got != `{"app":"openmausbot"}` {
		t.Fatalf("body = %q, want %q", got, `{"app":"openmausbot"}`)
	}
	if ct := rec.Header().Get("Content-Type"); !strings.HasPrefix(ct, "application/json") {
		t.Fatalf("content-type = %q", ct)
	}
}

// O invariante central do pareamento: uso único + expiração.
func TestPairing_SingleUse(t *testing.T) {
	gw := testGateway(t, "http://127.0.0.1:9")
	h := gw.handler()

	// mint
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("POST", "/api/auth/pairing", strings.NewReader(`{}`)))
	if rec.Code != http.StatusOK {
		t.Fatalf("mint status = %d", rec.Code)
	}
	var p pairing
	if err := json.NewDecoder(rec.Body).Decode(&p); err != nil {
		t.Fatalf("mint decode: %v", err)
	}
	if p.Code == "" || p.Link == "" {
		t.Fatalf("mint incompleto: %+v", p)
	}
	if !strings.Contains(p.Link, "/pair#code="+p.Code) {
		t.Fatalf("link fora do formato do upstream: %q", p.Link)
	}

	// list mostra o código aberto
	rec = httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("GET", "/api/auth/pairing", nil))
	if !strings.Contains(rec.Body.String(), p.Code) {
		t.Fatalf("list não mostra o código: %s", rec.Body.String())
	}

	// redeem 1ª vez: ok
	redeem := func() *httptest.ResponseRecorder {
		r := httptest.NewRecorder()
		h.ServeHTTP(r, httptest.NewRequest("POST", "/api/auth/pairing/redeem",
			strings.NewReader(`{"code":`+strconv_Quote(p.Code)+`}`)))
		return r
	}
	if r := redeem(); r.Code != http.StatusOK {
		t.Fatalf("1º redeem = %d (%s), want 200", r.Code, r.Body.String())
	}
	// redeem 2ª vez: recusado (uso único)
	if r := redeem(); r.Code != http.StatusGone {
		t.Fatalf("2º redeem = %d, want 410", r.Code)
	}
	// código desconhecido: recusado
	r := httptest.NewRecorder()
	h.ServeHTTP(r, httptest.NewRequest("POST", "/api/auth/pairing/redeem",
		strings.NewReader(`{"code":"XXXX-XXXX"}`)))
	if r.Code != http.StatusGone {
		t.Fatalf("redeem desconhecido = %d, want 410", r.Code)
	}
}

func strconv_Quote(s string) string {
	b, _ := json.Marshal(s)
	return string(b)
}

func TestPairing_Expired(t *testing.T) {
	cfg := config{addr: ":0", upstream: "http://127.0.0.1:9", publicURL: "http://localhost:8080", pairTTL: time.Millisecond}
	gw, err := newGateway(cfg)
	if err != nil {
		t.Fatal(err)
	}
	h := gw.handler()
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("POST", "/api/auth/pairing", strings.NewReader(`{}`)))
	var p pairing
	_ = json.NewDecoder(rec.Body).Decode(&p)
	time.Sleep(5 * time.Millisecond)
	r := httptest.NewRecorder()
	h.ServeHTTP(r, httptest.NewRequest("POST", "/api/auth/pairing/redeem",
		strings.NewReader(`{"code":`+strconv_Quote(p.Code)+`}`)))
	if r.Code != http.StatusGone {
		t.Fatalf("redeem expirado = %d, want 410", r.Code)
	}
	if !strings.Contains(r.Body.String(), "expired") {
		t.Fatalf("erro deveria dizer expired: %s", r.Body.String())
	}
}

func TestPairing_Cancel(t *testing.T) {
	gw := testGateway(t, "http://127.0.0.1:9")
	h := gw.handler()
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("POST", "/api/auth/pairing", strings.NewReader(`{}`)))
	var p pairing
	_ = json.NewDecoder(rec.Body).Decode(&p)
	r := httptest.NewRecorder()
	h.ServeHTTP(r, httptest.NewRequest("DELETE", "/api/auth/pairing/"+p.ID, nil))
	if r.Code != http.StatusOK {
		t.Fatalf("cancel = %d, want 200", r.Code)
	}
	r = httptest.NewRecorder()
	h.ServeHTTP(r, httptest.NewRequest("DELETE", "/api/auth/pairing/"+p.ID, nil))
	if r.Code != http.StatusNotFound {
		t.Fatalf("2º cancel = %d, want 404", r.Code)
	}
}

// Sem upstream, /api/events emite o frame hello no formato do upstream
// (server/index.ts L30501) e segura o stream com keepalive.
func TestEvents_DemoHello(t *testing.T) {
	gw := testGateway(t, "http://127.0.0.1:9")
	// upstreamOK sonda /api/health no 127.0.0.1:9 -> falha -> modo demonstração.
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	req := httptest.NewRequest("GET", "/api/events", nil).WithContext(ctx)
	rec := httptest.NewRecorder()
	done := make(chan struct{})
	go func() { gw.handler().ServeHTTP(rec, req); close(done) }()

	// Lê o primeiro frame com deadline: o handler só termina quando o
	// contexto é cancelado, então lemos do buffer via polling curto.
	deadline := time.Now().Add(2 * time.Second)
	for {
		if strings.Contains(rec.Body.String(), "event: hello") {
			break
		}
		if time.Now().After(deadline) {
			t.Fatalf("nenhum frame hello em 2s; body=%q", rec.Body.String())
		}
		time.Sleep(10 * time.Millisecond)
	}
	if ct := rec.Header().Get("Content-Type"); ct != "text/event-stream" {
		t.Fatalf("content-type = %q, want text/event-stream", ct)
	}
	body := rec.Body.String()
	if !strings.Contains(body, `"kind":"hello"`) || !strings.Contains(body, `"cursor":"demo:0"`) {
		t.Fatalf("frame hello fora do formato: %q", body)
	}
	cancel()
	select {
	case <-done:
	case <-time.After(2 * time.Second):
		t.Fatalf("handler não terminou após cancelar o contexto")
	}
}

// O proxy repassa método, path, corpo e headers ao harness.
func TestProxy_Passthrough(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/brand" {
			t.Errorf("upstream recebeu path %q", r.URL.Path)
		}
		if r.Header.Get("X-Forwarded-For") == "" {
			t.Errorf("X-Forwarded-For ausente")
		}
		w.Header().Set("X-Upstream", "yes")
		writeJSON(w, http.StatusOK, map[string]string{"name": "OpenMausBot"})
	}))
	defer upstream.Close()

	gw := testGateway(t, upstream.URL)
	rec := httptest.NewRecorder()
	gw.handler().ServeHTTP(rec, httptest.NewRequest("GET", "/api/brand", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d", rec.Code)
	}
	if rec.Header().Get("X-Upstream") != "yes" {
		t.Fatalf("header do upstream não voltou")
	}
	if !strings.Contains(rec.Body.String(), "OpenMausBot") {
		t.Fatalf("corpo não repassado: %s", rec.Body.String())
	}
}

// Upstream fora do ar -> 502 JSON, não hang nem 500 genérico.
func TestProxy_UpstreamDown(t *testing.T) {
	gw := testGateway(t, "http://127.0.0.1:9")
	rec := httptest.NewRecorder()
	gw.handler().ServeHTTP(rec, httptest.NewRequest("GET", "/api/bots", nil))
	if rec.Code != http.StatusBadGateway {
		t.Fatalf("status = %d, want 502", rec.Code)
	}
	if !strings.Contains(rec.Body.String(), "upstream unavailable") {
		t.Fatalf("corpo = %s", rec.Body.String())
	}
}

// O stream do upstream é repassado sem o gateway interpretar os frames.
func TestEvents_ProxyPassthrough(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		w.(http.Flusher).Flush()
		_, _ = io.WriteString(w, "event: hello\ndata: {\"kind\":\"hello\",\"cursor\":\"up:42\",\"resumed\":true}\n\n")
	}))
	defer upstream.Close()

	gw := testGateway(t, upstream.URL)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	req := httptest.NewRequest("GET", "/api/events", nil).WithContext(ctx)
	rec := httptest.NewRecorder()
	done := make(chan struct{})
	go func() { gw.handler().ServeHTTP(rec, req); close(done) }()
	deadline := time.Now().Add(2 * time.Second)
	for {
		if strings.Contains(rec.Body.String(), `"cursor":"up:42"`) {
			break
		}
		if time.Now().After(deadline) {
			t.Fatalf("frame do upstream não chegou; body=%q", rec.Body.String())
		}
		time.Sleep(10 * time.Millisecond)
	}
	cancel()
	<-done
}
