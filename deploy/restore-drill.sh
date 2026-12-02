#!/usr/bin/env bash
# 恢复演练：把备份恢复到一个临时库，校验表数量后删除，不影响生产库。
#
# 用法：
#   ./restore-drill.sh /opt/diet-agent-backups/diet_agent_20261202-030000.dump
#
# 建议每季度或每次大改 schema 后跑一次，确认备份真的能恢复。
set -euo pipefail
cd "$(dirname "$0")"

DUMP="${1:-}"
if [ -z "$DUMP" ] || [ ! -f "$DUMP" ]; then
  echo "用法: $0 <备份文件.dump>" >&2
  exit 1
fi

SCRATCH="diet_agent_restore_check"

cleanup() {
  docker compose exec -T db psql -U postgres -d postgres -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS ${SCRATCH};" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker compose exec -T db psql -U postgres -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS ${SCRATCH};"
docker compose exec -T db psql -U postgres -d postgres -v ON_ERROR_STOP=1 \
  -c "CREATE DATABASE ${SCRATCH};"

# pg_restore 从 stdin 读自定义格式备份；--no-owner/--no-privileges 避免角色差异报错
docker compose exec -T db pg_restore -U postgres -d "${SCRATCH}" \
  --no-owner --no-privileges --exit-on-error < "$DUMP"

docker compose exec -T db psql -U postgres -d "${SCRATCH}" -v ON_ERROR_STOP=1 \
  -c "SELECT count(*) AS tables FROM information_schema.tables WHERE table_schema IN ('core','knowledge','app','audit');"

echo "[restore-drill] ok: ${DUMP}"
