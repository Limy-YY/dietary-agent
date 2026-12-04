#!/bin/bash
set -euo pipefail
# 显式文件名：禁止 /delivery/04_*.sql 这类通配（BUG-055 / issue #20）。
echo "[initdb 60] acceptance 04 + 22 + 43 + summary"
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "/delivery/04_数据库整体验收.sql"
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "/delivery/22_数据补充验收_v1.2r2.sql"
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "/delivery/43_审核激活验收_v1.2r4.sql"
# 37 is_executed / 63 nutrition_tips / 71 superseded_at 必须真实落在 app.meal_plan 上
# （缺列会让后端 400/500：固定方案点「替换」时 superseded_at 是 BUG-083 的直接原因）。
meal_plan_cols=$(psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT string_agg(column_name, ',' ORDER BY column_name) FROM information_schema.columns WHERE table_schema='app' AND table_name='meal_plan' AND column_name IN ('is_executed','nutrition_tips','superseded_at');")
echo "[initdb 60] app.meal_plan cols: ${meal_plan_cols}"
case "$meal_plan_cols" in *is_executed*) ;; *) echo "[initdb 60] ASSERT FAIL: app.meal_plan.is_executed 缺失（37 未执行）"; exit 1 ;; esac
case "$meal_plan_cols" in *nutrition_tips*) ;; *) echo "[initdb 60] ASSERT FAIL: app.meal_plan.nutrition_tips 缺失（63 未执行）"; exit 1 ;; esac
case "$meal_plan_cols" in *superseded_at*) ;; *) echo "[initdb 60] ASSERT FAIL: app.meal_plan.superseded_at 缺失（71 未执行）"; exit 1 ;; esac
# 68 真实账号表必须存在（缺表会让注册/登录直接 500）。
user_account=$(psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='app' AND table_name='user_account';")
echo "[initdb 60] app.user_account tables: ${user_account}"
case "$user_account" in 1) ;; *) echo "[initdb 60] ASSERT FAIL: app.user_account 缺失（68 未执行）"; exit 1 ;; esac
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'dish=' || count(*) FROM core.dish WHERE NOT is_deleted;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'ingredient=' || count(*) FROM core.ingredient WHERE NOT is_deleted;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'fiber_calcium_dishes=' || count(*) FROM core.dish WHERE NOT is_deleted AND nutrition_snapshot ? 'dish_fiber_g' AND nutrition_snapshot ? 'dish_calcium_mg';"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'symptom_rows=' || count(*) || ' pending=' || count(*) FILTER (WHERE review_status='pending') || ' approved=' || count(*) FILTER (WHERE review_status='approved') || ' active=' || count(*) FILTER (WHERE is_active) FROM core.symptom_nutrient_map;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'condition_rules=' || count(*) || ' approved=' || count(*) FILTER (WHERE review_status='approved') || ' active=' || count(*) FILTER (WHERE is_active) FROM core.condition_nutrient_rule;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'production_rules=' || count(*) FROM app.v_production_condition_rules;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'review_activation=' || count(*) FROM audit.schema_migration WHERE migration_id IN ('2026-11-19-reverse-nutrition-activation','2026-11-19-condition-rule-review');"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'knowledge_total=' || count(*) FROM knowledge.knowledge_doc WHERE NOT is_deleted;"
# backlog 单独取数再用 shell 判断：psql -c 传中文会按客户端编码（Windows 下是 GBK）发过去，
# 服务端 UTF8 直接报 invalid byte sequence，整步 initdb 挂掉。中文只留在 echo 里。
BACKLOG=$(psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) FROM knowledge.v_embedding_backlog;")
echo "backlog=${BACKLOG:-0}"
# 建库期向量恒 >0（64 号灌库尚未运行，65 号还会改文档正文）：默认只告警不判，避免空库重建被卡。
if [ "${BACKLOG:-0}" -gt 0 ]; then
    echo "[initdb 60] WARN: 还有 ${BACKLOG} 篇文档没有向量，语义检索会静默退化为关键词兜底，04/22 验收仍会全绿。"
    echo "[initdb 60] WARN: 跑一次 database/64_知识库向量灌库.py --run（或 15_RAG灌库脚本.py），配法见 database/16_RAG对齐与灌库说明.md；"
    echo "[initdb 60] WARN: 灌完执行 database/67_知识库向量验收.sql，backlog 应为 0。"
fi
# 交付验收阶段可设 REQUIRE_EMBEDDINGS=1 复跑本步，让 backlog>0 直接判失败（建库期不设）。
if [ "${REQUIRE_EMBEDDINGS:-0}" = "1" ] && [ "${BACKLOG:-0}" -gt 0 ]; then
    echo "[initdb 60] ASSERT FAIL: REQUIRE_EMBEDDINGS=1 但 backlog=${BACKLOG}，先跑 database/64_知识库向量灌库.py --run 再复跑"
    exit 1
fi
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'condition_rows=' || count(*) FROM core.health_condition;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'migrations=' || count(*) FROM audit.schema_migration;"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'diet_app_super=' || rolsuper FROM pg_roles WHERE rolname='diet_app';"
psql -t -A -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 'server=' || version();"
echo "[initdb 60] done"
