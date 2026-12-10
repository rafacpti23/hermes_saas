package main

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// ---------------------------------------------------------------------------
// Planos (mesmos limites do Hermes SaaS — hermes_saas/app/core/plans.py)
// ---------------------------------------------------------------------------

func TestPlanPolicies(t *testing.T) {
	cases := map[string]struct {
		rpm           int
		daily, weekly float64
	}{
		"free":     {10, 1, 5},
		"pro":      {60, 10, 50},
		"business": {300, 50, 300},
	}
	for plan, want := range cases {
		p := planPolicy(plan)
		if p.RPM != want.rpm || p.DailyBudgetUSD != want.daily || p.WeeklyBudgetUSD != want.weekly {
			t.Errorf("plano %s: got %+v, want rpm=%d daily=%.0f weekly=%.0f", plan, p, want.rpm, want.daily, want.weekly)
		}
	}
	if got := planPolicy("business").AllowedModels; got != nil {
		t.Errorf("business devia liberar todos os modelos (nil), got %v", got)
	}
	if got := planPolicy("free").AllowedModels; len(got) == 0 {
		t.Errorf("free devia ter allowlist restrita, got %v", got)
	}
}

// ---------------------------------------------------------------------------
// Corpo do POST /api/keys — mesmo formato do cliente do Hermes SaaS
// ---------------------------------------------------------------------------

func TestBuildSubKeyBody(t *testing.T) {
	body := buildSubKeyBody("omc-cliente-acme-pro", "pro")
	if body["name"] != "omc-cliente-acme-pro" {
		t.Errorf("name: %v", body["name"])
	}
	if body["dailyUsageLimitUsd"] != 10.0 {
		t.Errorf("dailyUsageLimitUsd: %v", body["dailyUsageLimitUsd"])
	}
	if body["weeklyUsageLimitUsd"] != 50.0 {
		t.Errorf("weeklyUsageLimitUsd: %v", body["weeklyUsageLimitUsd"])
	}
	if body["quotaLimit"] != 15.0 {
		t.Errorf("quotaLimit: %v (esperado daily*1.5)", body["quotaLimit"])
	}
	if body["quotaWindow"] != "day" || body["quotaWarnAt"] != 0.8 {
		t.Errorf("quota: %v / %v", body["quotaWindow"], body["quotaWarnAt"])
	}
	rl, ok := body["rateLimits"].([]map[string]any)
	if !ok || len(rl) != 1 || rl[0]["windowSec"] != 60 || rl[0]["max"] != 60 {
		t.Errorf("rateLimits: %v", body["rateLimits"])
	}
	// business: models [] = todos liberados
	if m, _ := buildSubKeyBody("x", "business")["models"].([]string); len(m) != 0 {
		t.Errorf("business models devia ser [], got %v", m)
	}
}

// ---------------------------------------------------------------------------
// Cliente OmniRoute contra um gateway falso (httptest)
// ---------------------------------------------------------------------------

func fakeOmniRoute(t *testing.T) (*httptest.Server, *[]string) {
	t.Helper()
	var calls []string
	mux := http.NewServeMux()
	mux.HandleFunc("/api/keys", func(w http.ResponseWriter, r *http.Request) {
		calls = append(calls, r.Method+" "+r.URL.Path)
		if r.Header.Get("Authorization") != "Bearer demo-manage-key" {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		if r.Method == http.MethodGet {
			w.Header().Set("Content-Type", "application/json")
			w.Write([]byte(`{"keys":[]}`))
			return
		}
		if r.Method == http.MethodPost {
			b, _ := io.ReadAll(r.Body)
			var body map[string]any
			if err := json.Unmarshal(b, &body); err != nil {
				t.Errorf("corpo inválido: %v", err)
			}
			if body["name"] != "omc-teste-pro" {
				t.Errorf("name no POST: %v", body["name"])
			}
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusCreated)
			w.Write([]byte(`{"id":"key-123","key":"sk-or-fake-tenant-abc"}`))
			return
		}
		http.NotFound(w, r)
	})
	mux.HandleFunc("/api/keys/key-123", func(w http.ResponseWriter, r *http.Request) {
		calls = append(calls, r.Method+" "+r.URL.Path)
		if r.Method == http.MethodDelete {
			w.Write([]byte(`{}`))
			return
		}
		http.NotFound(w, r)
	})
	mux.HandleFunc("/api/usage/analytics", func(w http.ResponseWriter, r *http.Request) {
		calls = append(calls, r.Method+" "+r.URL.Path+"?"+r.URL.RawQuery)
		w.Header().Set("Content-Type", "application/json")
		w.Write([]byte(`{"keyId":"key-123","tokens_in":10,"tokens_out":5}`))
	})
	return httptest.NewServer(mux), &calls
}

func TestOmniRouteClientCreateDeleteUsage(t *testing.T) {
	srv, calls := fakeOmniRoute(t)
	defer srv.Close()
	cli := newOmniRouteClient(srv.URL, "demo-manage-key")
	ctx := context.Background()

	if !cli.ping(ctx) {
		t.Fatal("ping devia retornar true")
	}

	key, err := cli.createSubKey(ctx, "omc-teste-pro", "pro")
	if err != nil {
		t.Fatalf("createSubKey: %v", err)
	}
	if key.ID != "key-123" || key.RawKey != "sk-or-fake-tenant-abc" {
		t.Fatalf("sub-key: %+v", key)
	}

	raw, err := cli.usage(ctx, "key-123")
	if err != nil {
		t.Fatalf("usage: %v", err)
	}
	if !strings.Contains(string(raw), `"tokens_in":10`) {
		t.Errorf("usage cru inesperado: %s", raw)
	}

	if err := cli.deleteKey(ctx, "key-123"); err != nil {
		t.Fatalf("deleteKey: %v", err)
	}

	for _, want := range []string{
		"GET /api/keys",
		"POST /api/keys",
		"GET /api/usage/analytics?keyId=key-123",
		"DELETE /api/keys/key-123",
	} {
		found := false
		for _, c := range *calls {
			if c == want {
				found = true
			}
		}
		if !found {
			t.Errorf("chamada %q não aconteceu; chamadas: %v", want, *calls)
		}
	}
}

func TestOmniRouteClientCreateError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Error(w, `{"error":"bad key"}`, http.StatusUnauthorized)
	}))
	defer srv.Close()
	cli := newOmniRouteClient(srv.URL, "demo-manage-key")
	if _, err := cli.createSubKey(context.Background(), "x", "free"); err == nil {
		t.Fatal("createSubKey devia falhar com 401")
	} else if !strings.Contains(err.Error(), "401") {
		t.Errorf("erro devia citar o 401: %v", err)
	}
}

func TestOmniRouteClientRawKeyField(t *testing.T) {
	// O Hermes aceita "key" ou "rawKey" na resposta — o nosso também.
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.Write([]byte(`{"id":"k2","rawKey":"sk-or-rawkey-xyz"}`))
	}))
	defer srv.Close()
	cli := newOmniRouteClient(srv.URL, "demo-manage-key")
	key, err := cli.createSubKey(context.Background(), "x", "free")
	if err != nil {
		t.Fatal(err)
	}
	if key.RawKey != "sk-or-rawkey-xyz" {
		t.Errorf("rawKey: %q", key.RawKey)
	}
}

// ---------------------------------------------------------------------------
// Injeção no container: as 3 variáveis OPENAI_COMPAT_*
// ---------------------------------------------------------------------------

func TestProviderEnvArgs(t *testing.T) {
	cfg := Config{OmniRouteBaseURL: "https://ai.ramelseg.com.br/", OmniRouteModel: "auto"}
	prov := &providerConfig{Mode: "managed", Key: "sk-or-fake-tenant-abc"}
	args := providerEnvArgs(cfg, prov)
	want := []string{
		"-e", "OPENAI_COMPAT_URL=https://ai.ramelseg.com.br/v1",
		"-e", "OPENAI_COMPAT_API_KEY=sk-or-fake-tenant-abc",
		"-e", "OPENAI_COMPAT_MODEL=auto",
	}
	if len(args) != len(want) {
		t.Fatalf("args: %v, want %v", args, want)
	}
	for i := range want {
		if args[i] != want[i] {
			t.Errorf("args[%d]: %q, want %q", i, args[i], want[i])
		}
	}
	// Sem chave, nada é injetado.
	if got := providerEnvArgs(cfg, &providerConfig{Mode: "none"}); len(got) != 0 {
		t.Errorf("sem chave devia ser vazio, got %v", got)
	}
	if got := providerEnvArgs(cfg, nil); len(got) != 0 {
		t.Errorf("prov nil devia ser vazio, got %v", got)
	}
}

func TestOmniRouteInferenceURL(t *testing.T) {
	if got := omniRouteInferenceURL("https://ai.ramelseg.com.br"); got != "https://ai.ramelseg.com.br/v1" {
		t.Errorf("got %q", got)
	}
	if got := omniRouteInferenceURL("https://ai.ramelseg.com.br/"); got != "https://ai.ramelseg.com.br/v1" {
		t.Errorf("trailing slash: got %q", got)
	}
	if got := omniRouteInferenceURL("http://127.0.0.1:12028"); got != "http://127.0.0.1:12028/v1" {
		t.Errorf("got %q", got)
	}
}
