# Alívio do código — OpenMausBot Cloud (orquestrador Go)

Data: 2026-12-10 (trabalho da noite). Nada foi cortado: nenhuma funcionalidade
removida, API e painel continuam iguais por fora.

## Antes / depois (medido nesta VM)

| Medida | Antes | Depois | Como |
|---|---|---|---|
| Binário do orquestrador | ~14 MB | ~8,4 MB (−40%) | `make build` com `-trimpath -ldflags="-s -w"` |
| Binário do protótipo Gateway Go | ~8,9 MB (medido em 2026-12-10) | ~6,3 MB com as mesmas flags | `go build -trimpath -ldflags="-s -w"` |
| `go vet ./...` | limpo | limpo | — |
| `go test ./...` (orquestrador) | 7 testes (OmniRoute) passando | 7 testes passando | — |
| `go test ./...` (protótipo Gateway) | 8/8 passando | 8/8 passando | — |
| `gofmt -l .` | limpo | limpo | — |
| Linhas de `main.go` | 1.266 | ~1.250 | fusão pause/resume (abaixo) |

## O que foi aplicado

1. **Build enxuto (o maior ganho, zero risco):** criado
   `orchestrator/Makefile` com `make build` (`-trimpath -ldflags="-s -w"`),
   `make test`, `make vet`, `make fmt`. Só tira caminhos locais e símbolos
   de debug do binário; o comportamento não muda.
2. **Fusão de duplicação pause/resume:** `handlePauseInstance` e
   `handleResumeInstance` eram cópias quase idênticas (lock, busca, docker,
   erro, status, resposta). Viraram um helper
   `handlePauseResumeInstance(w, r, id, dockerCmd, verb, status)` com os
   dois handlers finos chamando-o. Mensagens de erro preservadas
   ("não consegui pausar" / "não consegui retomar").
3. **Branding (achado P1 da AUDITORIA.md):** "Open Mouse Cloud" restante
   em `main.go` (comentário do topo e log de startup) corrigido para
   "OpenMausBot Cloud". Zero ocorrências de "Open Mouse" no código agora.

## O que foi avaliado e NÃO mudado (motivo)

- **Dependências:** só 2 — `mattn/go-sqlite3` (SQLite, necessário) e
  `golang.org/x/crypto` (bcrypt, necessário). Não há dependência pesada
  para cortar; trocar o SQLite por outro banco seria trocar, não aliviar.
- **Painel (57 KB de HTML):** é um arquivo único embutido via `go:embed`;
  não é peso de runtime (só é servido sob demanda) e não vale minificar
  à mão — perderia legibilidade.
- **Gateway Go (protótipo):** stdlib pura, sem dependências; o alívio
  aqui é só o build enxuto acima. As 5 lacunas de revisão (ex.: mint de
  pareamento sem autenticação) estão em OPENMAUSBOT-MELHORIAS.md — são
  correções de segurança/arquitetura, não de peso, e não foram aplicadas
  no protótipo nesta noite para não mudar o comportamento validado.
- **Memória/startup do orquestrador:** processo único, sem cache em
  memória, SQLite local; não há gargalo mensurável aqui — o peso real
  está no container do OpenMausBot (ver leveza-openmausbot.md), não no
  orquestrador.

## Testes executados (após as mudanças)

- `gofmt -l .` — limpo; `go vet ./...` — limpo; `go test ./...` — ok.
- `make build` — binário 8,4 MB.
- Orquestrador servido na porta 8000: `GET /health` → 200 com bloco
  `omniroute`; `GET /` → 200, 57.425 bytes, aba "API & Documentação"
  presente; login demo → `{"user":"admin"}`; `POST /v1/instances` sem
  Docker → erro honesto 503-equivalente ("Docker não está disponível
  nesta máquina"), sem fingir que criou instância.
- Validação com container real: NÃO possível nesta VM (Docker não sobe
  containers aqui) — só na VPS.
