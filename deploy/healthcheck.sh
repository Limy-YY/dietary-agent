#!/usr/bin/env bash
# 部署健康检查：源目录 / compose / git / 容器 / API / 前端 / SSH / HTTPS / schema / 备份 / 磁盘。
# 供 cron 调用：*/15 * * * * .../healthcheck.sh >> /home/ubuntu/diet-health.log 2>&1
#
# 告警（可选）：
#   ALERT_WEBHOOK='https://...' ALERT_FORMAT=wecom|dingtalk|feishu|slack|generic bash healthcheck.sh
# 各格式只发失败项，不打印密钥。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
APP_URL="${APP_URL:-http://127.0.0.1:8080}"
HTTPS_URL="${HTTPS_URL:-}"
BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/diet-backups}"
MAX_BACKUP_AGE_HOURS="${MAX_BACKUP_AGE_HOURS:-26}"
DISK_MAX_PCT="${DISK_MAX_PCT:-90}"
ALERT_WEBHOOK="${ALERT_WEBHOOK:-}"
ALERT_FORMAT="${ALERT_FORMAT:-generic}"
STATE_FILE="${STATE_FILE:-/home/ubuntu/diet-health-state}"
FAIL_ALERT_INTERVAL_SECONDS="${FAIL_ALERT_INTERVAL_SECONDS:-3600}"
STAMP_FILE="${STAMP_FILE:-/home/ubuntu/diet-health-last-alert}"

fail=0
failures=()
ok() { echo "[health] OK   $*"; }
bad() { local msg="$*"; echo "[health] FAIL $msg" >&2; failures+=("$msg"); fail=1; }
warn() { echo "[health] WARN $*"; }

check_tcp() { # name port
  if timeout 3 bash -c "</dev/tcp/127.0.0.1/$2" 2>/dev/null; then
    ok "$1 端口 $2"
  else
    bad "$1 端口 $2 不可达"
  fi
}

send_alert() {
  [ -n "$ALERT_WEBHOOK" ] || return 0
  local text="$1" payload
  case "$ALERT_FORMAT" in
    wecom|dingtalk)
      payload="$(python3 -c 'import json,sys; print(json.dumps({"msgtype":"text","text":{"content":sys.argv[1]}}, ensure_ascii=False))' "$text")"
      ;;
    feishu)
      payload="$(python3 -c 'import json,sys; print(json.dumps({"msg_type":"text","content":{"text":sys.argv[1]}}, ensure_ascii=False))' "$text")"
      ;;
    *)
      payload="$(python3 -c 'import json,sys; print(json.dumps({"text":sys.argv[1]}, ensure_ascii=False))' "$text")"
      ;;
  esac
  curl -fsS --max-time 8 -X POST -H 'Content-Type: application/json' -d "$payload" "$ALERT_WEBHOOK" >/dev/null 2>&1 || true
}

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

root_code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 8 "$APP_URL/" 2>/dev/null)" || root_code=000
if [ "$root_code" = "200" ]; then
  ok "前端 $APP_URL/"
else
  bad "前端 HTTP ${root_code:-000}"
fi

check_tcp "SSH 443" 443
check_tcp "SSH 22" 22
if [ -n "$HTTPS_URL" ]; then
  https_code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 "$HTTPS_URL" 2>/dev/null)" || https_code=000
  if [ "$https_code" = "200" ]; then
    ok "HTTPS $HTTPS_URL"
  else
    bad "HTTPS HTTP ${https_code:-000}"
  fi
fi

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

prev="$(cat "$STATE_FILE" 2>/dev/null || true)"
if [ "$fail" -ne 0 ]; then
  echo "[health] FAILED"
  msg="[膳宝] 健康检查失败 $(hostname) $(date '+%F %T')"$'\n'"$(printf '%s\n' "${failures[@]}")"
  printf '%s\n' "$msg" > "$STATE_FILE"
  if [ -n "$ALERT_WEBHOOK" ]; then
    now="$(date +%s)"
    last="$(cat "$STAMP_FILE" 2>/dev/null || echo 0)"
    case "$last" in ''|*[!0-9]*) last=0 ;; esac
    if [ $((now - last)) -ge "$FAIL_ALERT_INTERVAL_SECONDS" ]; then
      send_alert "$msg"
      printf '%s\n' "$now" > "$STAMP_FILE"
    else
      echo "[health] ALERT SUPPRESSED (last sent $((now - last))s ago, interval ${FAIL_ALERT_INTERVAL_SECONDS}s)"
    fi
  fi
  exit 1
fi
if [ -n "$prev" ] && [ "$prev" != "OK" ]; then
  echo "[health] RECOVERED"
  send_alert "[膳宝] 健康检查已恢复 $(hostname) $(date '+%F %T')"$'\n'"此前失败项："$'\n'"$prev"
  rm -f "$STAMP_FILE"
fi
printf 'OK\n' > "$STATE_FILE"
echo "[health] OK"
