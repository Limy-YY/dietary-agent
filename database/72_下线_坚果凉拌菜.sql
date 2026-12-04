-- ============================================================================
-- 72 · 下线「蔬菜拌坚果」凉拌菜（2026-12-04）
-- 背景：DISH-175/176/177 是 11-23 为凑「坚果/种子物种覆盖」塞进凉拌菜的（49 号），
--   隔天 54 号已改口径：坚果 = 直接吃 / 混着吃 / 早餐加餐位，不塞进菜式当配料（IMP-057）。
--   这三道菜不符合真实吃法，却一直留在生成池：纯素菜池 23 道里占 3 道（13%）、
--   启用的 9 道凉拌菜里占 3 道（33%），其中「核桃仁拌木耳」还落在蔬菜加菜池 top-8 内，必现。
-- 做法：只关 A 裁剪开关 is_generation_enabled = false（沿用 47 号「可逆开关，不删行」口径），
--   并 touch updated_at 让 get_dish_facts 的数据指纹缓存失效。
--   同步把 dish_meta.commonness 改为 2（少见）：万一日后被重新打开，也不会挤进默认池 top-8。
-- 保留：DISH-178 芝麻拌黄瓜（真实家常凉菜，芝麻是点缀）、
--       DISH-054 芹菜拌花生（国家卫健委高血压食养指南来源、真实常见）。
-- 影响：菜式总数 222 / 基础菜 179 基线不变；04 验收脚本与 check_*_db.py 断言无需改动。
-- 幂等可重跑。
-- ============================================================================

BEGIN;

-- 1. 登记迁移日志
INSERT INTO audit.schema_migration (migration_id, description, applied_by)
VALUES ('2026-12-04-offline-nut-cold-dishes',
        '软下线 175 芹菜拌核桃仁 / 176 菠菜拌杏仁 / 177 核桃仁拌木耳（坚果不塞凉拌菜，IMP-057）；commonness 改 2；可逆。',
        current_user)
ON CONFLICT (migration_id) DO NOTHING;

-- 2. 关闭生成开关 + 降低常见度（不删行，历史方案仍可回看）
UPDATE core.dish
SET is_generation_enabled = false,
    dish_meta = CASE
        WHEN dish_meta IS NULL THEN NULL
        ELSE dish_meta || '{"commonness":2}'::jsonb
    END,
    updated_at = now()
WHERE NOT is_deleted
  AND dish_id IN ('DISH-175', 'DISH-176', 'DISH-177');

-- 3. 自检：三道必须全部下线；保留的两道存在且不被本迁移改动
--    （不强制断言 178/054 处于开启态：个别开发库可能因其他历史试验已关闭，迁移只负责不碰它们。）
DO $$
DECLARE off_n int; on_n int; keep_n int;
BEGIN
  SELECT count(*) INTO off_n FROM core.dish
   WHERE dish_id IN ('DISH-175', 'DISH-176', 'DISH-177')
     AND NOT is_deleted AND NOT is_generation_enabled;
  SELECT count(*) INTO on_n FROM core.dish
   WHERE dish_id IN ('DISH-175', 'DISH-176', 'DISH-177')
     AND NOT is_deleted AND is_generation_enabled;
  SELECT count(*) INTO keep_n FROM core.dish
   WHERE dish_id IN ('DISH-178', 'DISH-054')
     AND NOT is_deleted;

  IF off_n <> 3 THEN
    RAISE EXCEPTION '应下线 3 道坚果凉拌菜，实际下线 % 道', off_n;
  END IF;
  IF on_n <> 0 THEN
    RAISE EXCEPTION '仍有 % 道坚果凉拌菜在生成池', on_n;
  END IF;
  IF keep_n <> 2 THEN
    RAISE EXCEPTION '保留菜 178 芝麻拌黄瓜 / 054 芹菜拌花生 应存在 2 道，实际 % 道', keep_n;
  END IF;

  RAISE NOTICE '已下线 175/176/177（commonness=2）；178/054 未被本迁移改动；菜式总数不变。';
END $$;

COMMIT;
