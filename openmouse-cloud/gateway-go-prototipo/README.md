# Gateway OpenMausBot em Go — protótipo (prova de conceito)

Protótipo mínimo de um **Gateway em Go como camada separada**, na frente do
harness server Node do OpenMausBot. Não reescreve o OpenMausBot: é um
"strangler fig" — atende localmente o que é barato e sem estado e repassa o
resto para o upstream (`OMB_UPSTREAM`, default `http://127.0.0.1:8799`).

## O que ele prova (testado)

1. **Health com o contrato exato do upstream**: `GET /api/health` devolve
   `{"app":"openmausbot"}` — o mesmo corpo que `server/index.ts` L26531-26533
   devolve e que o healthcheck do Docker procura (`grep -q openmausbot`).
2. **Pareamento com o invariante central**: código de **uso único + expiração**
   (`POST /api/auth/pairing` minta; `POST /api/auth/pairing/redeem` consome;
   2º uso e código expirado são recusados com 410; `DELETE` cancela;
   `GET /api/auth/pairing` lista os abertos). O link segue o formato
   confirmado nos docs: `<publicUrl>/pair#code=…`.
3. **SSE**: `GET /api/events` repassa o stream do upstream sem interpretar os
   frames (o `hello`/`resume`/replay continua com o Node). Sem upstream,
   emite um frame `hello` no formato do upstream
   (`{"kind":"hello","cursor":"demo:0","resumed":false}`) com keepalive.
4. **Proxy transparente**: qualquer outra rota (`/api/brand`, `/api/bots`,
   estáticos etc.) vai para o harness com método, corpo e headers
   preservados; upstream fora do ar vira `502 {"error":"upstream unavailable"}`.

## O que ele NÃO prova (não confundir)

- Não replica o auth do upstream (sessões com cookie, PKCE, códigos
  member/extension, revogação por dispositivo, `/.well-known/.../environment`).
  O `redeem` aqui devolve uma sessão opaca em memória — é um placeholder.
- Não fala com engines (Claude/Codex), DuckDB/SQLite, Composio, Boat nem com
  o barramento de eventos. Tudo isso continua no Node, atrás do proxy.
- O formato do código de pareamento (8 caracteres base32 `XXXX-XXXX`) é do
  protótipo; o formato exato do upstream não foi verificado no código lido.

## Como rodar

```sh
# Go 1.25+; sem dependências externas (só stdlib)
go test ./...          # 8 testes, ~0,04s
go vet ./...
go run .               # escuta :8080; OMB_UPSTREAM=http://127.0.0.1:8799
```

Variáveis: `OMB_GATEWAY_ADDR` (default `:8080`), `OMB_UPSTREAM` (default
`http://127.0.0.1:8799`), `OMB_PUBLIC_URL` (default `http://localhost:8080`),
`OMB_PAIR_TTL` (default `10m`).

Teste manual:

```sh
curl -s localhost:8080/api/health
# {"app":"openmausbot"}
curl -s -X POST localhost:8080/api/auth/pairing -d '{}'
# {"id":"pair-…","code":"XXXX-XXXX","expiresAt":"…","link":"http://localhost:8080/pair#code=XXXX-XXXX","chatOnly":false}
curl -s -N localhost:8080/api/events   # sem upstream: frame hello de demonstração
```

## Números medidos (neste protótipo, não no upstream)

Medido em 2026-12-10 nesta VM (Go 1.25.4, build estático `CGO_ENABLED=0`):

| Medida | Valor |
|---|---|
| Binário | 9.364.583 bytes (~8,9 MB) |
| RSS em idle (sem tráfego, logo após subir) | ~7 MB |
| Testes | 8/8 passando (`go test ./...`, ~0,04 s) |

Para comparação, os números do upstream são os documentados pelo próprio
projeto (não medidos aqui): servidor parado ~1 GB de RAM e ~20 threads; cada
bot trabalhando ~700 MB. Ou seja: a camada de borda em Go é ~2 ordens de
grandeza mais leve que o servidor Node parado — mas ela **não substitui** o
servidor; só o precede. O ganho real por tenant é o que esta camada permite
desligar/compartilhar no Node (ex.: 1 Caddy a menos por tenant, health e
pareamento sem acordar o harness), não a troca do harness em si.

## Arquivos

- `main.go` — wiring: escuta, graceful shutdown.
- `gateway.go` — handlers (health, pareamento, SSE, proxy) e o store de
  pareamento em memória.
- `gateway_test.go` — 8 testes com `httptest` (sem rede externa).
- `go.mod` — módulo `omb-gateway-go`, Go 1.25, zero dependências.
