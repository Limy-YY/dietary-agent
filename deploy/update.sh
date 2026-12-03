#!/usr/bin/env bash
# 一键更新：环境检查 → git pull → 构建 → 启动 → 打 SHA tag → schema/健康检查
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
cd "$REPO_DIR"

echo "[update] 环境检查"
bash "$SCRIPT_DIR/check-env.sh"

echo "[update] 拉取代码"
git pull --ff-only
SHA="$(git rev-parse --short HEAD)"
echo "[update] 目标提交 $SHA"

echo "[update] 迁移检查"
if ! bash "$SCRIPT_DIR/migrate.sh" --check; then
  echo "[update] 有待执行迁移；先运行: bash $SCRIPT_DIR/migrate.sh --apply（会先备份）" >&2
  exit 1
fi

cd "$SCRIPT_DIR"
echo "[update] 构建镜像"
docker compose build

echo "[update] 启动服务"
docker compose up -d

echo "[update] 打镜像 tag"
for svc in backend agent frontend; do
  docker tag "diet-agent-${svc}:latest" "diet-agent-${svc}:${SHA}" 2>/dev/null || true
done
docker tag diet-agent-pg:1.2r4 "diet-agent-pg:${SHA}" 2>/dev/null || true
printf '%s\n' "$SHA" > .deployed-sha
echo "[update] 当前部署 $SHA（记录在 deploy/.deployed-sha）"

echo "[update] 等待服务健康"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS --max-time 5 http://127.0.0.1:8080/api/health 2>/dev/null | grep -q '"status":"ok"'; then
    ok=1
    break
  fi
  sleep 2
done
if [ "$ok" -ne 1 ]; then
  echo "[update] FAIL: 健康检查未通过" >&2
  docker compose ps
  exit 1
fi

echo "[update] schema 检查"
bash "$SCRIPT_DIR/check-schema.sh"
echo "[update] 完成"
