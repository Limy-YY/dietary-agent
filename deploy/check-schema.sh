#!/usr/bin/env bash
# 部署 schema 检查：验证关键表/列/向量 backlog；不改数据。
# 依赖当前目录的 docker-compose.yml 与运行中的 db 容器。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

psql_q() { docker compose exec -T db psql -U postgres -d diet_agent -t -A -c "$1" </dev/null 2>/dev/null | tr -d '\r'; }

fail=0
check_eq() { # name expected actual
  if [ "$2" = "$3" ]; then
    echo "[check-schema] OK   $1"
  else
    echo "[check-schema] FAIL $1（期望 $2，实际 ${3:-<空>}）"
    fail=1
  fi
}

check_eq "app.user_account" "1" "$(psql_q "SELECT count(*) FROM information_schema.tables WHERE table_schema='app' AND table_name='user_account';")"
check_eq "app.meal_plan.is_executed" "1" "$(psql_q "SELECT count(*) FROM information_schema.columns WHERE table_schema='app' AND table_name='meal_plan' AND column_name='is_executed';")"
check_eq "app.meal_plan.nutrition_tips" "1" "$(psql_q "SELECT count(*) FROM information_schema.columns WHERE table_schema='app' AND table_name='meal_plan' AND column_name='nutrition_tips';")"
check_eq "knowledge.knowledge_doc.embedding" "1" "$(psql_q "SELECT count(*) FROM information_schema.columns WHERE table_schema='knowledge' AND table_name='knowledge_doc' AND column_name='embedding';")"
check_eq "knowledge backlog=0" "0" "$(psql_q "SELECT count(*) FROM knowledge.v_embedding_backlog;")"

dishes="$(psql_q "SELECT count(*) FROM core.dish WHERE NOT is_deleted;" || echo '?')"
if [ "${dishes:-0}" -ge 200 ] 2>/dev/null; then
  echo "[check-schema] OK   core.dish=$dishes"
else
  echo "[check-schema] WARN core.dish=$dishes（期望 ≥200）"
fi

echo "[check-schema] 最近迁移记录："
psql_q "SELECT migration_id FROM audit.schema_migration ORDER BY applied_at DESC NULLS LAST LIMIT 5;" | sed 's/^/  - /'

echo "[check-schema] 迁移清单检查"
if ! bash "$SCRIPT_DIR/migrate.sh" --check; then
  echo "[check-schema] FAIL 有待执行迁移" >&2
  fail=1
fi

if [ "$fail" -ne 0 ]; then
  echo "[check-schema] FAILED（新表/列缺失时，请手动执行对应 database/NN_*.sql；initdb 只在空数据卷执行）" >&2
  exit 1
fi
echo "[check-schema] OK"
