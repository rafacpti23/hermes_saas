// Command gateway é um protótipo mínimo de um Gateway OpenMausBot em Go.
//
// Ele NÃO reescreve o OpenMausBot. Ele é uma camada fina (edge) na frente do
// harness server Node existente ("strangler fig"): atende localmente o que é
// barato e sem estado (health, pareamento, SSE de demonstração) e repassa
// todo o resto para o upstream (127.0.0.1:8799 por padrão).
//
// Uso:
//
//	OMB_UPSTREAM=http://127.0.0.1:8799 OMB_PUBLIC_URL=http://localhost:8080 go run .
//	# sem upstream, o modo demonstração responde /api/health, /pair e /api/events sozinho.
//
// Variáveis: OMB_GATEWAY_ADDR (default :8080), OMB_UPSTREAM (default
// http://127.0.0.1:8799), OMB_PUBLIC_URL (default http://localhost:8080),
// OMB_PAIR_TTL (default 10m).
package main

import (
	"context"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	cfg := configFromEnv()
	gw, err := newGateway(cfg)
	if err != nil {
		log.Fatalf("gateway: %v", err)
	}

	srv := &http.Server{
		Addr:              cfg.addr,
		Handler:           gw.handler(),
		ReadHeaderTimeout: 10 * time.Second,
	}

	go func() {
		log.Printf("gateway: listening on %s (upstream %s, public %s)", cfg.addr, cfg.upstream, cfg.publicURL)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("gateway: listen: %v", err)
		}
	}()

	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGTERM, syscall.SIGINT)
	<-stop
	log.Printf("gateway: shutting down")
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
}
