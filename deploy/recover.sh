#!/usr/bin/env bash
# 源码目录丢失/损坏时，从裸仓库重建工作目录；保留 deploy/.env 与 backups。
# 建议在服务器上另存一份到仓库外（如 /home/ubuntu/recover-diet.sh），目录丢失时仍可执行。
set -euo pipefail

REPO_DIR="${REPO_DIR:-/home/ubuntu/diet-agent-git}"
BARE_REPO="${BARE_REPO:-/home/ubuntu/diet-agent.git}"
BRANCH="${BRANCH:-style/dialogue-prose}"
ENV_SRC="${ENV_SRC:-/home/ubuntu/diet-agent-old/deploy/.env}"
BACKUP_SRC="${BACKUP_SRC:-/home/ubuntu/diet-agent-old/deploy/backups}"

if [ -d "$REPO_DIR/.git" ]; then
  echo "[recover] $REPO_DIR 已存在且是 git 仓库，无需恢复" >&2
  exit 0
fi
if [ ! -d "$BARE_REPO" ]; then
  echo "[recover] 裸仓库不存在: $BARE_REPO" >&2
  exit 1
fi
if [ ! -f "$ENV_SRC" ]; then
  echo "[recover] 找不到原 deploy/.env: $ENV_SRC（请手动从容器 env 或备份恢复）" >&2
  exit 1
fi

tmp="${REPO_DIR}.recover-$$"
echo "[recover] clone $BARE_REPO -> $tmp"
git clone --branch "$BRANCH" "$BARE_REPO" "$tmp"
install -m 600 "$ENV_SRC" "$tmp/deploy/.env"
if [ -d "$BACKUP_SRC" ]; then
  cp -a "$BACKUP_SRC" "$tmp/deploy/"
fi

if [ -e "$REPO_DIR" ]; then
  broken="${REPO_DIR}.broken-$(date +%Y%m%d-%H%M%S)"
  echo "[recover] 旧目录移到 $broken"
  mv "$REPO_DIR" "$broken"
fi
mv "$tmp" "$REPO_DIR"

cd "$REPO_DIR/deploy"
echo "[recover] 构建并启动"
docker compose up -d --build
echo "[recover] 健康检查"
bash healthcheck.sh
echo "[recover] 完成"
