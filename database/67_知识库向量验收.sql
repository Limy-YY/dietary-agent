\set ON_ERROR_STOP on
\pset pager off

-- =============================================================================
-- 67_知识库向量验收.sql（灌库后硬验收门）
--
-- 为什么单独成一个文件、而不塞进 04 / 60_verify：
--   04 与 docker/initdb/60_verify.sh 都在【建库期】执行，那一刻 64 号灌库尚未运行
--   （且 65 号会改文档正文，把文档重新打回待灌队列），向量恒为 0。
--   在 04/60 里硬断言 backlog=0 会让每次空库重建都失败。
--   因此把"向量是否灌齐"的断言放到灌库【之后】单独执行，作为交付/验收门。
--
-- 判据（与 issue 完全一致）：
--   knowledge.v_embedding_backlog 必须为 0；
--   knowledge.knowledge_doc 中 embedding IS NOT NULL 的行数必须等于未删除文档数。
--
-- 用法：psql -v ON_ERROR_STOP=1 -d <库> -f 67_知识库向量验收.sql
--       退出码非 0 即不通过；灌库方法见 database/64_知识库向量灌库_使用说明.md
-- =============================================================================

DO $$
DECLARE
    v_total   integer;
    v_emb     integer;
    v_backlog integer;
BEGIN
    SELECT count(*),
           count(*) FILTER (WHERE embedding IS NOT NULL)
      INTO v_total, v_emb
      FROM knowledge.knowledge_doc
     WHERE NOT is_deleted;

    IF v_total = 0 THEN
        RAISE WARNING 'knowledge.knowledge_doc 为空，跳过向量验收（知识库尚未初始化？）';
        RETURN;
    END IF;

    SELECT count(*) INTO v_backlog FROM knowledge.v_embedding_backlog;

    IF v_backlog <> 0 OR v_emb <> v_total THEN
        RAISE EXCEPTION
            '向量未灌齐：backlog=%, with_emb=%/%。先执行 database/64_知识库向量灌库.py --run（Windows 可双击 database/灌库.bat），再重跑本验收。',
            v_backlog, v_emb, v_total;
    END IF;

    RAISE NOTICE '向量验收通过：with_emb=%/%, backlog=0', v_emb, v_total;
END
$$;

-- 摘要输出，便于在日志/CI 里留痕
SELECT 'docs'     AS item, count(*)::text AS value
  FROM knowledge.knowledge_doc WHERE NOT is_deleted
UNION ALL
SELECT 'with_emb', count(*)::text
  FROM knowledge.knowledge_doc WHERE NOT is_deleted AND embedding IS NOT NULL
UNION ALL
SELECT 'backlog',  count(*)::text
  FROM knowledge.v_embedding_backlog
ORDER BY item;
