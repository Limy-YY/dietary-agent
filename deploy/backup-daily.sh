#!/usr/bin/env bash
# 每日数据库备份：pg_dump -> backups/backup-<timestamp>.sql
# 保留最近 14 天；失败/不完整时删除残文件并以非零退出。
# 用法：bash deploy/backup-daily.sh（也可由 cron 调用）
set -euo pipefail
umask 077
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

BACKUP_DIR="backups"
LOG_FILE="$BACKUP_DIR/backup.log"
mkdir -p "$BACKUP_DIR"

ts="$(date +%Y%m%d-%H%M%S)"
file="$BACKUP_DIR/backup-${ts}.sql"

echo "[$(date '+%F %T')] start -> $file" >> "$LOG_FILE"

if ! docker compose exec -T db pg_dump -U postgres diet_agent > "$file" 2>>"$LOG_FILE"; then
  echo "[$(date '+%F %T')] ERROR: pg_dump failed" >> "$LOG_FILE"
  rm -f "$file"
  exit 1
fi

if ! grep -q 'PostgreSQL database dump complete' "$file"; then
  echo "[$(date '+%F %T')] ERROR: incomplete dump" >> "$LOG_FILE"
  rm -f "$file"
  exit 1
fi

size="$(du -h "$file" | cut -f1)"
sha="$(sha256sum "$file" | cut -d' ' -f1)"
echo "[$(date '+%F %T')] OK $file size=$size sha256=$sha" >> "$LOG_FILE"

# 只清理每日备份，保留 initial-*.sql 等手工备份
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'backup-*.sql' -mtime +14 -print -delete >> "$LOG_FILE" 2>&1

echo "[$(date '+%F %T')] done" >> "$LOG_FILE"
