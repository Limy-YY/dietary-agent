#!/usr/bin/env bash
# 每日数据库备份：pg_dump 自定义格式到宿主机目录，按保留天数清理旧文件。
#
# 用法：
#   ./backup-db.sh
#   BACKUP_DIR=/data/backups KEEP_DAYS=14 ./backup-db.sh
#
# cron 示例（每天 03:00）：
#   0 3 * * * cd /path/to/github仓库/deploy && bash backup-db.sh >> /var/log/diet-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")"

BACKUP_DIR="${BACKUP_DIR:-/opt/diet-agent-backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="${BACKUP_DIR}/diet_agent_${STAMP}.dump"

mkdir -p "$BACKUP_DIR"
# 任一步失败时删掉半成品，避免把空/损坏文件当成可用备份
trap 'rm -f "$OUT"' ERR

# 必须在容器内用 postgres 账号 dump；diet_backend 对 knowledge 只读，dump 不完整
docker compose exec -T db pg_dump -U postgres -d diet_agent -Fc > "$OUT"

if [ ! -s "$OUT" ]; then
  echo "[backup] 备份为空，已删除: $OUT" >&2
  rm -f "$OUT"
  exit 1
fi

# 只清理本脚本命名规则下的旧备份
find "$BACKUP_DIR" -maxdepth 1 -name 'diet_agent_*.dump' -type f -mtime +"$KEEP_DAYS" -delete
echo "[backup] ok: $OUT ($(du -h "$OUT" | cut -f1))"
