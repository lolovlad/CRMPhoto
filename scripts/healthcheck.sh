#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
port="${NGINX_HTTP_PORT:-8080}"
if [ -f .env ]; then
  value="$(grep -E '^NGINX_HTTP_PORT=' .env | tail -n 1 | cut -d= -f2- || true)"
  if [ -n "${value}" ]; then
    port="${value}"
  fi
fi
curl -fsS "http://127.0.0.1:${port}/health"
echo
