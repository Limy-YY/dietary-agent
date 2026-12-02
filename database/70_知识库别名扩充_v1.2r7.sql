-- IMP-090 P0：知识库口语别名扩充。
-- 目标：43 篇文档每篇 5~10 个别名，改善「三高、贫血、夜盲、抽筋、脚气病、晒太阳补维D」等口语问法。
-- 只改 meta_data.aliases，不改 content，不需要重灌向量。
\set ON_ERROR_STOP on
BEGIN;

WITH additions(stable_key, extra) AS (
    VALUES
    ('nutrient:calcium:overview', '["钙元素", "补钙", "缺钙", "骨质疏松", "骨密度", "腿抽筋", "抽筋", "肌肉痉挛"]'::jsonb),
    ('nutrient:copper:overview', '["铜元素", "补铜", "缺铜", "贫血", "抗氧化"]'::jsonb),
    ('nutrient:dietary_fiber:overview', '["膳食纤维", "纤维", "粗纤维", "便秘", "排便", "肠道健康", "饱腹"]'::jsonb),
    ('nutrient:folate:overview', '["叶酸", "叶酸片", "备孕", "孕期", "神经管缺陷", "巨幼细胞性贫血"]'::jsonb),
    ('nutrient:iodine:overview', '["碘元素", "补碘", "缺碘", "碘盐", "甲状腺", "甲状腺功能", "大脖子病", "克汀病"]'::jsonb),
    ('nutrient:iron:overview', '["铁元素", "补铁", "缺铁", "缺铁性贫血", "贫血", "铁剂", "铁片"]'::jsonb),
    ('nutrient:magnesium:overview', '["镁元素", "补镁", "缺镁", "抽筋", "腿抽筋", "肌肉痉挛", "神经紧张"]'::jsonb),
    ('nutrient:manganese:overview', '["锰元素", "补锰", "缺锰", "抗氧化", "伤口愈合", "骨骼"]'::jsonb),
    ('nutrient:omega_3:overview', '["ω-3", "欧米伽3", "鱼油", "深海鱼", "不饱和脂肪酸"]'::jsonb),
    ('nutrient:phosphorus:overview', '["磷元素", "补磷", "缺磷", "高磷", "肾脏控磷", "佝偻病", "骨骼"]'::jsonb),
    ('nutrient:potassium:overview', '["钾元素", "补钾", "缺钾", "低钾", "高钾", "富钾", "抽筋", "肌肉痉挛", "便秘"]'::jsonb),
    ('nutrient:selenium:overview', '["硒元素", "补硒", "缺硒", "抗氧化", "甲状腺", "免疫"]'::jsonb),
    ('nutrient:sodium:overview', '["钠元素", "盐", "食盐", "控盐", "减盐", "低钠", "隐形盐", "高钠"]'::jsonb),
    ('nutrient:vitamin_a:overview', '["维A", "维生素A", "夜盲", "夜视力", "干眼", "皮肤干燥"]'::jsonb),
    ('nutrient:vitamin_b12:overview', '["维B12", "维生素B12", "B12", "巨幼细胞性贫血", "贫血", "素食者", "神经"]'::jsonb),
    ('nutrient:vitamin_b1:overview', '["维B1", "维生素B1", "B1", "脚气病", "食欲不振", "神经炎", "能量代谢"]'::jsonb),
    ('nutrient:vitamin_b2:overview', '["维B2", "维生素B2", "B2", "口角炎", "唇炎", "舌炎", "口腔溃疡", "抗氧化"]'::jsonb),
    ('nutrient:vitamin_b3:overview', '["维B3", "维生素B3", "B3", "癞皮病", "糙皮病", "食欲不振"]'::jsonb),
    ('nutrient:vitamin_b5:overview', '["维B5", "维生素B5", "B5", "能量代谢", "皮肤"]'::jsonb),
    ('nutrient:vitamin_b6:overview', '["维B6", "维生素B6", "B6", "口角炎", "贫血", "神经"]'::jsonb),
    ('nutrient:vitamin_b7:overview', '["维B7", "维生素B7", "B7", "脱发", "掉发", "指甲", "皮肤"]'::jsonb),
    ('nutrient:vitamin_c:overview', '["维C", "维生素C", "坏血病", "牙龈出血", "免疫力", "抗氧化", "铁吸收"]'::jsonb),
    ('nutrient:vitamin_d:overview', '["维D", "维生素D", "D3", "晒太阳", "骨质疏松", "骨密度", "佝偻病"]'::jsonb),
    ('nutrient:vitamin_e:overview', '["维E", "维生素E", "抗氧化", "生育酚", "皮肤"]'::jsonb),
    ('nutrient:vitamin_k:overview', '["维K", "维生素K", "凝血", "骨代谢", "骨质疏松"]'::jsonb),
    ('nutrient:zinc:overview', '["锌元素", "补锌", "缺锌", "味觉减退", "伤口愈合", "免疫力", "食欲不振", "脱发"]'::jsonb),
    ('topic:allergen_substitution', '["过敏", "无麸质", "花生过敏", "海鲜过敏"]'::jsonb),
    ('topic:balance_plate', '["一日三餐", "荤素搭配", "食物搭配", "膳食结构", "营养均衡", "中国居民膳食指南"]'::jsonb),
    ('topic:child_nutrition', '["孩子", "青少年", "长身体", "挑食", "零食"]'::jsonb),
    ('topic:ckd_diet', '["肾病", "肾功能不全", "透析", "高钾", "高磷", "控磷"]'::jsonb),
    ('topic:diabetes_diet', '["血糖", "高血糖", "胰岛素抵抗", "糖耐量", "升糖", "三高"]'::jsonb),
    ('topic:elderly_nutrition', '["65岁", "65岁以上", "银发", "老年", "咀嚼", "吞咽"]'::jsonb),
    ('topic:fatty_liver_diet', '["护肝", "肝脂肪", "非酒精性脂肪肝", "减重", "戒酒", "果糖"]'::jsonb),
    ('topic:food_safety_leftover', '["剩饭", "隔夜饭", "食物中毒", "加热", "变质"]'::jsonb),
    ('topic:hyperlipidemia_diet', '["血脂高", "血脂异常", "降脂", "饱和脂肪", "反式脂肪", "三高"]'::jsonb),
    ('topic:hypertension_diet', '["降压", "三高", "控盐", "低盐", "钠钾", "血压"]'::jsonb),
    ('topic:hyperuricemia_diet', '["高尿酸", "痛风发作", "低嘌呤", "海鲜", "啤酒", "果糖"]'::jsonb),
    ('topic:lactation_nutrition', '["母乳", "哺乳", "奶水", "产后恢复", "月子"]'::jsonb),
    ('topic:pregnancy_nutrition', '["孕早期", "孕中期", "孕晚期", "妊娠", "孕妇饮食"]'::jsonb),
    ('topic:raw_food_risk', '["生吃", "半生不熟", "生鱼片", "生鸡蛋", "生蚝"]'::jsonb),
    ('topic:sodium_potassium_balance', '["钠钾平衡", "盐摄入", "酱油", "腌菜", "加工食品"]'::jsonb),
    ('topic:weight_loss_diet', '["控卡"]'::jsonb),
    ('topic:whole_grain_staple', '["全谷", "精米白面", "升糖", "主食怎么选", "粗细搭配"]'::jsonb)
)
UPDATE knowledge.knowledge_doc d
SET meta_data = jsonb_set(
        COALESCE(d.meta_data, '{}'::jsonb),
        '{aliases}',
        (
            SELECT jsonb_agg(DISTINCT to_jsonb(x))
            FROM (
                SELECT jsonb_array_elements_text(
                    COALESCE(d.meta_data -> 'aliases', '[]'::jsonb)
                ) AS x
                UNION
                SELECT jsonb_array_elements_text(a.extra)
                FROM additions a
                WHERE a.stable_key = d.stable_key
            ) s
        ),
        true
    ),
    updated_at = now()
FROM additions a
WHERE d.stable_key = a.stable_key
  AND NOT d.is_deleted;

-- 维生素 A：补「夜里看不清 / 晚上看不清」口语说法，并去掉两个不常用的化学形态名，保持 10 个别名。
UPDATE knowledge.knowledge_doc
SET meta_data = jsonb_set(
        COALESCE(meta_data, '{}'::jsonb),
        '{aliases}',
        (
            SELECT jsonb_agg(DISTINCT to_jsonb(value))
            FROM (
                SELECT value
                  FROM jsonb_array_elements_text(
                      COALESCE(meta_data -> 'aliases', '[]'::jsonb)
                  )
                 WHERE value NOT IN ('视黄醛', '视黄酸')
                UNION
                SELECT unnest(ARRAY['夜里看不清', '晚上看不清']::text[])
            ) s
        ),
        true
    ),
    updated_at = now()
WHERE stable_key = 'nutrient:vitamin_a:overview'
  AND NOT is_deleted;

-- 自检：每篇至少 5 个别名、无重复、关键口语词已入库。
DO $$
DECLARE
    v_min integer;
    v_dups integer;
BEGIN
    SELECT min(jsonb_array_length(COALESCE(meta_data -> 'aliases', '[]'::jsonb)))
      INTO v_min
      FROM knowledge.knowledge_doc
     WHERE NOT is_deleted;
    IF v_min < 5 THEN
        RAISE EXCEPTION 'IMP-090：仍有文档别名少于 5 个（min=%）', v_min;
    END IF;

    SELECT count(*) INTO v_dups
      FROM (
        SELECT d.stable_key, a.value
          FROM knowledge.knowledge_doc d
          CROSS JOIN LATERAL jsonb_array_elements_text(
              COALESCE(d.meta_data -> 'aliases', '[]'::jsonb)
          ) a(value)
         WHERE NOT is_deleted
         GROUP BY 1, 2
        HAVING count(*) > 1
      ) x;
    IF v_dups > 0 THEN
        RAISE EXCEPTION 'IMP-090：同一文档存在重复别名 % 组', v_dups;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM knowledge.knowledge_doc
         WHERE stable_key = 'nutrient:iron:overview'
           AND NOT is_deleted
           AND meta_data -> 'aliases' ? '贫血'
    ) THEN
        RAISE EXCEPTION 'IMP-090：铁文档缺少「贫血」别名';
    END IF;
END $$;

INSERT INTO audit.schema_migration (migration_id, description, applied_by)
VALUES (
    'imp-090-knowledge-aliases-expand',
    'IMP-090：43 篇知识文档口语别名扩充到每篇 5~10 个',
    'data'
)
ON CONFLICT (migration_id) DO NOTHING;

COMMIT;
