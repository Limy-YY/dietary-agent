#!/usr/bin/env bash
# 回滚到已构建的某个 commit tag（仅 backend/agent/frontend）。
# 注意：数据库 schema 不会回滚；若新版本改过表结构，请按备份恢复或手动回退。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

SHA="${1:-}"
if [ -z "$SHA" ]; then
  echo "用法: $0 <commit-sha>   （可用镜像 tag 见: docker images | grep diet-agent）" >&2
  exit 1
fi

for svc in backend agent frontend; do
  if ! docker image inspect "diet-agent-${svc}:${SHA}" >/dev/null 2>&1; then
    echo "缺少镜像 diet-agent-${svc}:${SHA}；无法回滚到该提交" >&2
    exit 1
  fi
done

for svc in backend agent frontend; do
  docker tag "diet-agent-${svc}:${SHA}" "diet-agent-${svc}:latest"
done
docker compose up -d --force-recreate backend agent frontend
printf '%s\n' "$SHA" > .deployed-sha
echo "[rollback] 已回滚 backend/agent/frontend 到 $SHA"
echo "[rollback] 注意：数据库 schema 未回滚；若新版本改过表结构，请按备份恢复或手动回退。"

echo "[rollback] 等待服务健康"
for _ in $(seq 1 20); do
  if curl -fsS --max-time 5 http://127.0.0.1:8080/api/health 2>/dev/null | grep -q '"status":"ok"'; then
    echo "[rollback] 健康检查 OK"
    exit 0
  fi
  sleep 2
done
echo "[rollback] WARN: 健康检查未在 40s 内恢复，请检查 docker compose ps / logs" >&2
exit 1
