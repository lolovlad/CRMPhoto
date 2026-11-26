#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Создан .env из .env.example. Проверьте пароли перед общим доступом."
fi
docker compose up -d --build
docker compose ps
