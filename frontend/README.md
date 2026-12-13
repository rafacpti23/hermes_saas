# Hermes — Frontend (v1: tela de entrada)

Stack: **React 18 + Vite + TypeScript + Tailwind CSS**. Build estático, servível por qualquer
host estático ou pelo próprio backend (`serve_frontend.py` na raiz do repo).

## Rodar

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # gera dist/
npm run preview    # serve o dist/
```

## Configuração

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `VITE_API_URL` | *(vazio)* | Base da API. Vazio = **modo demonstração**: aceita `admin@hermes.local` / `hermes123`, sem rede. |

Copie `.env.example` para `.env` e aponte para o backend:

```
VITE_API_URL=http://localhost:8000
```

## Contrato esperado do backend

Tela de entrada = só o fluxo de acesso. A tela do cliente (área logada) fica para a v2.

`POST {VITE_API_URL}/auth/login`

```json
{ "email": "user@empresa.com", "password": "••••••" }
```

Respostas tratadas pela tela:

| HTTP | UI |
| --- | --- |
| `200` + `{ "access_token", "user"{ "name", "email" } }` | grava token (ver `src/lib/auth.ts`) e segue para a área logada |
| `400` (e-mail/senha ausentes ou inválidos) | mensagem do backend, se houver, senão a padrão |
| `401` / `403` | "E-mail ou senha incorretos. Confira e tente de novo." |
| `429` | "Muitas tentativas seguidas. Aguarde um instante." |
| `5xx` | "Nosso servidor não respondeu agora. Tente em instantes." |
| rede/timeout (12 s) | "Não conseguimos falar com o servidor. Verifique sua conexão." |

Headers: `Content-Type: application/json`, `Accept: application/json`.

Onde o token é guardado (`src/lib/auth.ts`):
- `localStorage["hermes.token"]` — token de acesso;
- `localStorage["hermes.user"]` — `{ name, email }` para a saudação.

Para integrar com o backend atual (`app/auth.py`, cookie `access_token`, HS256), troque só o
`login()` de `src/lib/auth.ts`; o resto da tela não muda.

## Estados da tela (QA)

Capturas em `qa-shots/`: idle, senha errada, e-mail inválido, carregando, sucesso, mobile.

Estados implementados:

- **Carregando** — botão com spinner e `aria-busy`; cartão com barra no topo; campos desabilitados;
  segundo clique não dispara outra requisição.
- **Erro de credenciais** — área de mensagem com altura reservada (`min-h`) + `aria-live="polite"`,
  então a mensagem aparece sem empurrar o layout; o cartão faz um *shake* curto (respeita
  `prefers-reduced-motion`) e o foco vai para o campo de senha.
- **Validação inline** — e-mail vazio/formato inválido e senha curta são marcados no próprio campo,
  com `aria-invalid` e `aria-describedby`.
- **Sucesso** — confirmação, limpeza da senha e transição para a área logada.
- **Mobile** — uma coluna, painel de marca vira cabeçalho compacto.

## Deploy

Build estático em `dist/`. No repo, o backend já serve a pasta:

```bash
npm run build && cd .. && python -m serve_frontend
```

Para host estático (Nginx, Vercel, Cloudflare Pages), publique `dist/` e configure o
`VITE_API_URL` no build. Em Nginx, evite cache do `index.html` (`Cache-Control: no-cache`).
