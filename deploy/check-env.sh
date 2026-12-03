#!/usr/bin/env bash
# 部署环境变量检查：必填键存在且非空；本地 .env 与 deploy/.env 的相关键一致性。
# 不打印任何密钥值。用法：bash deploy/check-env.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
ENV_FILE="${DEPLOY_ENV_FILE:-$SCRIPT_DIR/.env}"

fail=0
say() { echo "[check-env] $*"; }
bad() { echo "[check-env] ERROR: $*" >&2; fail=1; }

if [ ! -f "$ENV_FILE" ]; then
  bad "缺少 $ENV_FILE（复制 .env.example 为 .env 并填写）"
  exit 1
fi

declare -A ENV
while IFS='=' read -r key value; do
  key="${key%%[[:space:]]*}"
  case "$key" in ''|\#*) continue ;; esac
  ENV["$key"]="${value%$'\r'}"
done < "$ENV_FILE"

REQUIRED=(POSTGRES_PASSWORD JWT_SECRET DEEPSEEK_API_KEY EMBEDDING_API_KEY)
OPTIONAL=(DIET_BACKEND_PASSWORD DEEPSEEK_MODEL DEEPSEEK_BASE_URL EMBEDDING_BASE_URL EMBEDDING_MODEL HTTP_PORT)

for key in "${REQUIRED[@]}"; do
  if [ -z "${ENV[$key]:-}" ]; then bad "缺少必填键 $key"; fi
done
for key in "${OPTIONAL[@]}"; do
  if [ -z "${ENV[$key]:-}" ]; then say "提示：$key 未显式设置，使用 compose 默认值"; fi
done

# 本地仓库存在 backend/.env / agent/.env 时，检查相关键是否与 deploy/.env 一致（只报键名，不打印值）
compare_keys=(DEEPSEEK_API_KEY DEEPSEEK_MODEL DEEPSEEK_BASE_URL EMBEDDING_API_KEY EMBEDDING_BASE_URL EMBEDDING_MODEL)
for f in "$REPO_DIR/backend/.env" "$REPO_DIR/agent/.env"; do
  [ -f "$f" ] || continue
  source_name="$(basename "$(dirname "$f")")/.env"
  while IFS='=' read -r key value; do
    key="${key%%[[:space:]]*}"
    case "$key" in ''|\#*) continue ;; esac
    for ck in "${compare_keys[@]}"; do
      if [ "$key" = "$ck" ] && [ -n "${ENV[$ck]:-}" ] && [ "${value%$'\r'}" != "${ENV[$ck]}" ]; then
        say "提示：$ck 与 $source_name 不一致（deploy 以 .env 为准）"
      fi
    done
  done < "$f"
done

if [ "$fail" -ne 0 ]; then
  echo "[check-env] FAILED" >&2
  exit 1
fi
say "OK"
