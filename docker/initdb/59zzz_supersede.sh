#!/bin/bash
set -euo pipefail
# 71 提供 meal_plan.superseded_at / superseded_by_plan_id、状态枚举放行 superseded、
# fixed → superseded 守卫放行、recent_micro_balance 去重（BUG-018 / BUG-083）。
# nullglob 兜底：交付包漏文件时跳过并提示，00 预检应已拦住。
echo "[initdb 59zzz] apply 71 (plan supersede) if present"
shopt -s nullglob
files=(/delivery/71_*.sql)
if [ ${#files[@]} -eq 0 ]; then
  echo "[initdb 59zzz] skip: no 71_*.sql in /delivery (supersede migration missing — should be caught by preflight 00)"
  exit 0
fi
for f in "${files[@]}"; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$f"
done
echo "[initdb 59zzz] ok"
