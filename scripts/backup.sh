#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
stamp="$(date +%Y%m%d_%H%M%S)"
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-crm}" "${POSTGRES_DB:-photography_crm}" > "backups/photography_crm_${stamp}.sql"
echo "Резервная копия: backups/photography_crm_${stamp}.sql"
