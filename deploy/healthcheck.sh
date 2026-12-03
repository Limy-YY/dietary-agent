#!/usr/bin/env bash
# 部署健康检查：源目录 / compose / git / 容器 / API / schema / 备份 / 磁盘。
# 供 cron 调用：*/15 * * * * .../healthcheck.sh >> /home/ubuntu/diet-health.log 2>&1
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
APP_URL="${APP_URL:-http://127.0.0.1:8080}"
BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/diet-backups}"
MAX_BACKUP_AGE_HOURS="${MAX_BACKUP_AGE_HOURS:-26}"
DISK_MAX_PCT="${DISK_MAX_PCT:-90}"
ALERT_WEBHOOK="${ALERT_WEBHOOK:-}"

fail=0
ok() { echo "[health] OK   $*"; }
bad() { echo "[health] FAIL $*" >&2; fail=1; }
warn() { echo "[health] WARN $*"; }

[ -d "$REPO_DIR" ] && ok "源目录 $REPO_DIR" || bad "源目录不存在 $REPO_DIR"
[ -f "$SCRIPT_DIR/docker-compose.yml" ] && ok "compose 文件" || bad "缺少 $SCRIPT_DIR/docker-compose.yml"
if git -C "$REPO_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  ok "git HEAD $(git -C "$REPO_DIR" rev-parse --short HEAD)"
else
  bad "不是 git 仓库：$REPO_DIR"
fi

if command -v docker >/dev/null 2>&1; then
  unhealthy="$(docker ps --filter "name=diet-agent-" --format '{{.Names}} {{.Status}}' | grep -v 'healthy' || true)"
  if [ -z "$unhealthy" ]; then
    ok "容器全部 healthy"
  else
    bad "存在非 healthy 容器: $unhealthy"
  fi
else
  bad "docker 不可用"
fi

body="$(curl -fsS --max-time 8 "$APP_URL/api/health" 2>/dev/null || true)"
if printf '%s' "$body" | grep -q '"status":"ok"' && printf '%s' "$body" | grep -q '"database":"ok"'; then
  ok "API $APP_URL"
else
  bad "API 健康检查失败: ${body:-no response}"
fi

# schema 检查（调用 check-schema.sh 的退出码，细节手动运行脚本查看）
if [ -f "$SCRIPT_DIR/check-schema.sh" ]; then
  if bash "$SCRIPT_DIR/check-schema.sh" >/dev/null 2>&1; then
    ok "schema 检查"
  else
    bad "schema 检查失败（运行 deploy/check-schema.sh 查看）"
  fi
fi

latest="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name '*.dump' -printf '%T@ %p\n' 2>/dev/null | sort -nr | head -n 1 | cut -d' ' -f2-)"
if [ -n "$latest" ] && [ -f "$latest" ]; then
  age_h=$(( ( $(date +%s) - $(stat -c %Y "$latest") ) / 3600 ))
  if [ "$age_h" -le "$MAX_BACKUP_AGE_HOURS" ]; then
    ok "最新备份 ${age_h}h: $latest"
  else
    bad "备份过期 ${age_h}h（阈值 ${MAX_BACKUP_AGE_HOURS}h）: $latest"
  fi
else
  bad "备份目录 $BACKUP_DIR 没有 .dump"
fi

disk_pct="$(df -P / | awk 'NR==2 {gsub(/%/,"",$5); print $5}')"
if [ "${disk_pct:-100}" -lt "$DISK_MAX_PCT" ]; then
  ok "磁盘 ${disk_pct}%"
else
  bad "磁盘 ${disk_pct}%（阈值 ${DISK_MAX_PCT}%）"
fi

if [ "$fail" -ne 0 ]; then
  echo "[health] FAILED"
  if [ -n "$ALERT_WEBHOOK" ]; then
    curl -fsS --max-time 8 -X POST -H 'Content-Type: application/json' \
      -d "{\"text\":\"[膳宝] 健康检查失败: $(hostname) $(date '+%F %T')\"}" \
      "$ALERT_WEBHOOK" >/dev/null 2>&1 || true
  fi
  exit 1
fi
echo "[health] OK"
