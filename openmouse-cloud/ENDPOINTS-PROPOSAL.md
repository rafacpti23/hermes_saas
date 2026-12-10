# Propostas de endpoints novos (não implementadas)

> `main.go` não foi alterado neste trabalho (outro agente está mexendo nele).
> Estas são propostas para o dono do backend avaliar. Nada aqui foi
> implementado no frontend — o painel não chama nenhum destes endpoints.

## 1. Servir o OpenAPI no próprio orquestrador

| Item | Proposta |
|---|---|
| Rota | `GET /openapi.json` |
| Auth | pública (é documentação; não expõe segredo) |
| Retorno | o conteúdo de `openmouse-cloud/openapi.json` com `Content-Type: application/json` |
| Motivo | hoje o painel linka o spec no GitHub (raw.githubusercontent.com), que só existe depois do push. Servir local deixa a doc sempre casada com a versão rodada. |
| Implementação | `//go:embed openapi.json` + handler estático, igual ao `panel.html` já faz. ~10 linhas. |

Opcional: `GET /docs` servindo uma UI (Swagger UI / Redoc) por cima do mesmo JSON.
Não é obrigatório para a Papi — o JSON cru já basta.

## 2. (Futuro, fora do escopo) Webhook de status

Quando a Papi precisar ser avisada sem polling, avaliar `POST /v1/instances/{id}`
com eventos (`instance.created`, `instance.error`, `instance.deleted`) para uma
URL configurada. Não há nada no `main.go` hoje para isso — é só uma ideia para
quando o billing/integração avançar.
