# OpenMausBot Cloud — build do orquestrador
# Build enxuto: -trimpath tira caminhos locais, -ldflags "-s -w" tira
# símbolos/debug. Binário cai de ~14 MB para ~8,4 MB, sem mudar nada no
# comportamento. Use sempre `make build` (ou `make test` antes de subir).
GO ?= go
BIN ?= openmouse-cloud

.PHONY: build test vet fmt clean

build:
	$(GO) build -trimpath -ldflags="-s -w" -o $(BIN) .

test:
	$(GO) test ./...

vet:
	$(GO) vet ./...

fmt:
	$(GO) fmt ./...

clean:
	rm -f $(BIN)
