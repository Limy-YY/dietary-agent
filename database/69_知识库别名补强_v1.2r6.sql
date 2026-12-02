-- IMP-089：补知识库别名，避免字面支持门槛把域内问句误判为「未覆盖」。
-- 只改 meta_data.aliases，不改 content，因此不需要重灌向量。
-- 幂等：重复执行只会把同样的别名合并一次。
\set ON_ERROR_STOP on
BEGIN;

-- 「减脂」是用户高频说法，但减重期文档原 aliases 只有 减重/减肥/瘦身。
UPDATE knowledge.knowledge_doc
SET meta_data = jsonb_set(
        COALESCE(meta_data, '{}'::jsonb),
        '{aliases}',
        (
            SELECT jsonb_agg(DISTINCT to_jsonb(x))
            FROM (
                SELECT jsonb_array_elements_text(
                    COALESCE(meta_data -> 'aliases', '[]'::jsonb)
                ) AS x
                UNION
                SELECT unnest(ARRAY['减脂', '减脂期', '减肥餐', '掉秤']::text[])
            ) s
        ),
        true
    ),
    updated_at = now()
WHERE stable_key = 'topic:weight_loss_diet'
  AND NOT is_deleted;

-- 自检：别名没补上就整体回滚，避免「脚本报成功、数据没变」。
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM knowledge.knowledge_doc
        WHERE stable_key = 'topic:weight_loss_diet'
          AND NOT is_deleted
          AND meta_data -> 'aliases' ? '减脂'
    ) THEN
        RAISE EXCEPTION 'IMP-089：减重期文档缺少「减脂」别名';
    END IF;
END $$;

INSERT INTO audit.schema_migration (migration_id, description, applied_by)
VALUES (
    'imp-089-knowledge-aliases',
    'IMP-089：减重期文档补「减脂」等别名，支撑相关性门槛',
    'data'
)
ON CONFLICT (migration_id) DO NOTHING;

COMMIT;
