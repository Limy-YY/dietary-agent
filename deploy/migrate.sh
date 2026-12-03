#!/usr/bin/env bash
# 轻量迁移检查/应用：读取 database/migrations.manifest。
#   bash deploy/migrate.sh --check   # 只检查；有待执行则退出 1
#   bash deploy/migrate.sh --apply   # 先备份，再按清单应用并登记到 audit.schema_migration
#   bash deploy/migrate.sh --register# 把「已应用但未登记」的迁移补登记（不执行 SQL）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
MANIFEST="$REPO_DIR/database/migrations.manifest"
MODE="${1:---check}"
BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/diet-backups}"

[ -f "$MANIFEST" ] || { echo "[migrate] 缺少 $MANIFEST" >&2; exit 2; }
cd "$SCRIPT_DIR"

psql_q() { docker compose exec -T db psql -U postgres -d diet_agent -t -A -c "$1" </dev/null 2>/dev/null | tr -d '\r'; }

if [ "$(psql_q "SELECT to_regclass('audit.schema_migration') IS NOT NULL;")" != "t" ]; then
  echo "[migrate] audit.schema_migration 不存在，无法做迁移检查" >&2
  exit 2
fi

pending=()
while IFS='|' read -r id file check desc; do
  id="$(printf '%s' "$id" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
  [ -z "$id" ] && continue
  case "$id" in \#*) continue ;; esac
  applied="$(psql_q "SELECT count(*) FROM audit.schema_migration WHERE migration_id = '$id';")"
  if [ "${applied:-0}" -gt 0 ]; then
    echo "[migrate] OK             $id"
    continue
  fi
  present="$(psql_q "$check" | head -n 1)"
  if [ "$present" = "t" ] || [ "$present" = "1" ]; then
    if [ "$MODE" = "--register" ]; then
      psql_q "INSERT INTO audit.schema_migration (migration_id, description, applied_by) VALUES ('$id', '$desc', 'migrate.sh --register') ON CONFLICT (migration_id) DO NOTHING;" >/dev/null
      echo "[migrate] 已登记         $id"
    else
      echo "[migrate] 已应用(未登记) $id"
    fi
    continue
  fi
  echo "[migrate] PENDING        $id  ($file)  $desc"
  pending+=("$id|$file|$desc")
done < "$MANIFEST"

if [ "${#pending[@]}" -eq 0 ]; then
  echo "[migrate] 全部已应用"
  exit 0
fi

if [ "$MODE" = "--check" ] || [ "$MODE" = "--register" ]; then
  echo "[migrate] ${#pending[@]} 项待执行；先备份再运行: bash deploy/migrate.sh --apply" >&2
  exit 1
fi

if [ "$MODE" != "--apply" ]; then
  echo "用法: $0 --check | --apply | --register" >&2
  exit 2
fi

echo "[migrate] 应用前备份到 $BACKUP_DIR"
BACKUP_DIR="$BACKUP_DIR" bash "$SCRIPT_DIR/backup-db.sh"

for entry in "${pending[@]}"; do
  IFS='|' read -r id file desc <<< "$entry"
  echo "[migrate] apply $id ($file)"
  docker compose exec -T db psql -U postgres -d diet_agent -v ON_ERROR_STOP=1 < "$REPO_DIR/database/$file"
  psql_q "INSERT INTO audit.schema_migration (migration_id, description, applied_by) VALUES ('$id', '$desc', 'migrate.sh') ON CONFLICT (migration_id) DO NOTHING;" >/dev/null
  echo "[migrate] recorded $id"
done

echo "[migrate] 应用完成，复查"
bash "$SCRIPT_DIR/migrate.sh" --check
