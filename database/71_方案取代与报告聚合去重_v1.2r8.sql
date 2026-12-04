-- ============================================================
-- 71_方案取代与报告聚合去重_v1.2r8.sql
--
-- 背景（BUG-083）：BUG-018 的「替换旧方案」代码（backend/app/routers/mealplan.py
-- 的 fix_plan）依赖 meal_plan.superseded_at / superseded_by_plan_id、状态枚举里的
-- 'superseded'、以及 fixed → superseded 的守卫放行；BUG 记录里引用的
-- database/39_方案取代与报告聚合去重_v1.2r3.sql 实际从未进入仓库（39 前缀被
-- 过敏原修订占用），库也从未升级。于是点「替换」时单条 UPDATE 直接报：
--   (psycopg.errors.UndefinedColumn) column "superseded_at" of relation
--   "meal_plan" does not exist
--
-- 本文件补齐四件事（与 BUG-018 记录的三层修复对齐）：
--   1) app.meal_plan 增加 superseded_at / superseded_by_plan_id 两列（含自引用外键）；
--   2) meal_plan_status_check 放行 'superseded'（原枚举只有 draft/candidates/fixed）；
--   3) guard_meal_plan_update 放行且仅放行 fixed → superseded，并自动清空 fixed_at；
--   4) app.recent_micro_balance 按 (slot_date, meal_type, display_order) 去重，
--      同槽位只取 fixed_at 最新的一份，与 nutrition.py::_load_selected_window 同口径，
--      避免历史遗留的多份 fixed 方案叠加进微量回溯。
--
-- 幂等：ADD COLUMN IF NOT EXISTS / DROP CONSTRAINT IF EXISTS / CREATE OR REPLACE。
-- 已有库手动应用：
--   docker cp database/71_方案取代与报告聚合去重_v1.2r8.sql diet-agent-db:/tmp/71.sql
--   docker exec diet-agent-db psql -U postgres -d diet_agent -v ON_ERROR_STOP=1 -f /tmp/71.sql
-- 空库重建：docker/initdb/59zzz_supersede.sh 自动应用（随镜像构建）。
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1) 取代关系列
-- ------------------------------------------------------------
ALTER TABLE app.meal_plan
    ADD COLUMN IF NOT EXISTS superseded_at timestamp with time zone,
    ADD COLUMN IF NOT EXISTS superseded_by_plan_id bigint;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'app.meal_plan'::regclass
          AND conname = 'meal_plan_superseded_by_fkey'
    ) THEN
        ALTER TABLE app.meal_plan
            ADD CONSTRAINT meal_plan_superseded_by_fkey
            FOREIGN KEY (superseded_by_plan_id)
            REFERENCES app.meal_plan(meal_plan_id);
    END IF;
END
$$;

COMMENT ON COLUMN app.meal_plan.superseded_at IS '被新固定方案取代的时间；仅 status=superseded 时有值。';
COMMENT ON COLUMN app.meal_plan.superseded_by_plan_id IS '取代本方案的新方案 id；仅 status=superseded 时有值。';

-- ------------------------------------------------------------
-- 2) 状态枚举放行 superseded
-- ------------------------------------------------------------
ALTER TABLE app.meal_plan DROP CONSTRAINT IF EXISTS meal_plan_status_check;
ALTER TABLE app.meal_plan
    ADD CONSTRAINT meal_plan_status_check
    CHECK (status = ANY (ARRAY[
        'draft'::text, 'candidates'::text, 'fixed'::text, 'superseded'::text
    ]));

-- ------------------------------------------------------------
-- 3) 守卫触发器：fixed 仍只读，但允许被取代
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION app.guard_meal_plan_update() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_bad_slot_count integer;
BEGIN
    -- fixed 方案只读；唯一例外是「被新方案取代」这一个状态流转。
    IF OLD.status = 'fixed' AND NEW.status <> 'superseded' THEN
        IF ROW(
            NEW.user_id, NEW.plan_type, NEW.plan_date, NEW.goal_energy_kcal,
            NEW.macro_ratio, NEW.meals, NEW.sources, NEW.start_date, NEW.end_date,
            NEW.status, NEW.generation_request, NEW.generation_context,
            NEW.micro_balance_window_start, NEW.micro_balance_window_end,
            NEW.fixed_at, NEW.agent_version, NEW.data_version, NEW.derived_from_plan_id
        ) IS DISTINCT FROM ROW(
            OLD.user_id, OLD.plan_type, OLD.plan_date, OLD.goal_energy_kcal,
            OLD.macro_ratio, OLD.meals, OLD.sources, OLD.start_date, OLD.end_date,
            OLD.status, OLD.generation_request, OLD.generation_context,
            OLD.micro_balance_window_start, OLD.micro_balance_window_end,
            OLD.fixed_at, OLD.agent_version, OLD.data_version, OLD.derived_from_plan_id
        ) THEN
            RAISE EXCEPTION 'meal plan % is fixed and read-only', OLD.meal_plan_id
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF NOT (
        NEW.status = OLD.status
        OR (OLD.status = 'draft' AND NEW.status = 'candidates')
        OR (OLD.status = 'candidates' AND NEW.status = 'fixed')
        OR (OLD.status = 'fixed' AND NEW.status = 'superseded')
    ) THEN
        RAISE EXCEPTION 'invalid meal plan status transition: % -> %',
            OLD.status, NEW.status USING ERRCODE = '23514';
    END IF;

    -- 取代时清空 fixed_at（满足 meal_plan_fixed_at_check: 非 fixed 必须为 NULL），并补取代时间
    IF NEW.status = 'superseded' AND OLD.status <> 'superseded' THEN
        NEW.fixed_at := NULL;
        NEW.superseded_at := COALESCE(NEW.superseded_at, now());
    END IF;

    IF NEW.status IN ('candidates', 'fixed') AND OLD.status <> NEW.status THEN
        SELECT count(*) INTO v_bad_slot_count
        FROM app.meal_slot s
        LEFT JOIN LATERAL (
            SELECT count(*) AS candidate_count
            FROM app.meal_candidate c
            WHERE c.meal_slot_id = s.meal_slot_id
        ) x ON true
        WHERE s.meal_plan_id = NEW.meal_plan_id
          AND x.candidate_count NOT BETWEEN 2 AND 3;

        IF NOT EXISTS (
            SELECT 1 FROM app.meal_slot s
            WHERE s.meal_plan_id = NEW.meal_plan_id
        ) OR v_bad_slot_count > 0 THEN
            RAISE EXCEPTION 'plan % must have 2-3 candidates for every meal slot',
                NEW.meal_plan_id USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.status = 'fixed' AND OLD.status <> 'fixed' THEN
        IF EXISTS (
            SELECT 1 FROM app.meal_slot s
            WHERE s.meal_plan_id = NEW.meal_plan_id
              AND s.selected_candidate_id IS NULL
        ) THEN
            RAISE EXCEPTION 'plan % cannot be fixed before every slot selects a candidate',
                NEW.meal_plan_id USING ERRCODE = '23514';
        END IF;
        NEW.fixed_at := COALESCE(NEW.fixed_at, now());
    END IF;

    NEW.updated_at := now();
    RETURN NEW;
END
$$;

-- ------------------------------------------------------------
-- 4) 微量回溯按餐位去重
--    历史窗口内可能残留同日期段的多份 fixed 方案；不去重会把同一天同一餐
--    重复计入。DISTINCT ON 只保留 fixed_at 最新的一份（NULL 排最后）。
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION app.recent_micro_balance(
    p_user_id text, p_window_start date, p_window_end date
) RETURNS TABLE(
    nutrient_id text, nutrient_name text, unit text, total_value numeric,
    selected_meal_count bigint, known_meal_count bigint, missing_meal_count bigint
)
    LANGUAGE sql STABLE
    AS $_$
WITH selected_meals AS (
    SELECT DISTINCT ON (s.slot_date, s.meal_type, s.display_order)
        c.candidate_id, c.micro_estimate
    FROM app.meal_plan p
    JOIN app.meal_slot s ON s.meal_plan_id = p.meal_plan_id
    JOIN app.meal_candidate c ON c.candidate_id = s.selected_candidate_id
    WHERE p.user_id = p_user_id
      AND p.status = 'fixed'
      AND NOT p.is_deleted
      AND s.slot_date BETWEEN p_window_start AND p_window_end
    ORDER BY s.slot_date, s.meal_type, s.display_order,
             p.fixed_at DESC NULLS LAST, s.meal_slot_id DESC
), expanded AS (
    SELECT
        k.nutrient_id,
        k.name_zh,
        k.unit,
        k.display_order,
        sm.candidate_id,
        CASE
            WHEN jsonb_typeof(sm.micro_estimate -> k.nutrient_id) = 'number'
                THEN (sm.micro_estimate ->> k.nutrient_id)::numeric
            WHEN jsonb_typeof(sm.micro_estimate -> k.nutrient_id) = 'object'
                 AND COALESCE(sm.micro_estimate -> k.nutrient_id ->> 'value', '')
                     ~ '^-?[0-9]+([.][0-9]+)?$'
                THEN (sm.micro_estimate -> k.nutrient_id ->> 'value')::numeric
            ELSE NULL
        END AS nutrient_value
    FROM app.v_key_micronutrient k
    LEFT JOIN selected_meals sm ON true
)
SELECT
    e.nutrient_id,
    e.name_zh,
    e.unit,
    COALESCE(sum(e.nutrient_value), 0),
    count(e.candidate_id),
    count(e.nutrient_value),
    count(e.candidate_id) - count(e.nutrient_value)
FROM expanded e
GROUP BY e.nutrient_id, e.name_zh, e.unit
ORDER BY min(e.display_order);
$_$;

COMMIT;
