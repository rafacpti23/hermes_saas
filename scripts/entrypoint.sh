#!/bin/sh
# Sobe FastAPI (REST) e opcionalmente MCP server em paralelo

set -e

echo "[orchestrator] iniciando FastAPI na porta 8000..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 &
API_PID=$!

if [ "$MCP_ENABLED" = "true" ]; then
  echo "[orchestrator] iniciando MCP server na porta ${MCP_PORT:-8765}..."
  python -m app.mcp_server &
  MCP_PID=$!
fi

# trap pra shutdown limpo
trap "kill $API_PID ${MCP_PID:-} 2>/dev/null" SIGTERM SIGINT

wait
