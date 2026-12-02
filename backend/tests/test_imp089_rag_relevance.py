"""IMP-089：知识检索结果侧相关性门槛回归。"""
import unittest
from unittest.mock import patch

from app.routers import agent


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _RoutingDb:
    """按 SQL 类型返回不同假行，覆盖 hybrid / 关键词兜底两条路。"""

    def __init__(self, hybrid_rows=None, keyword_rows=None, fail_hybrid=False):
        self.hybrid_rows = hybrid_rows or []
        self.keyword_rows = keyword_rows or []
        self.fail_hybrid = fail_hybrid
        self.rolled_back = False

    def execute(self, statement, params):
        sql = str(statement)
        if "knowledge.search_documents" in sql:
            if self.fail_hybrid:
                raise RuntimeError("search_documents unavailable")
            return _Rows(self.hybrid_rows)
        if "FROM knowledge.knowledge_doc" in sql:
            return _Rows(self.keyword_rows)
        # _match_nutrients / _embedding_stats / nutrient_knowledge
        return _Rows([])

    def rollback(self):
        self.rolled_back = True


def _hybrid_row(
    *, doc_id=1, title="高血压人群膳食要点", content="控盐是第一位的。",
    sim=0.55, vector_rank=1, text_rank=None, meta=None,
):
    return {
        "knowledge_doc_id": doc_id,
        "title": title,
        "category": "病种",
        "content": content,
        "score": 0.0164,
        "vector_rank": vector_rank,
        "text_rank": text_rank,
        "vector_similarity": sim,
        "source": "成人高血压食养指南（2023年版）",
        "source_id": "NHC-HTN-2023",
        "meta_data": meta or {},
        "source_url": None,
    }


def _keyword_row(
    *, doc_id=1, title="高血压人群膳食要点", content="控盐是第一位的。", meta=None,
):
    return {
        "knowledge_doc_id": doc_id,
        "title": title,
        "content": content,
        "category": "病种",
        "source": "成人高血压食养指南（2023年版）",
        "source_id": "NHC-HTN-2023",
        "source_url": None,
        "meta_data": meta or {},
        "boost": 1.0,
    }


def _hybrid(query, db, top_k=5):
    with patch.object(agent, "embed_text", return_value=[0.1]), \
            patch.object(agent, "_embedding_stats",
                         return_value={"with_emb": 43, "total_docs": 43}):
        return agent._search_hybrid(query, top_k, db)


class DocSupportTests(unittest.TestCase):
    def test_alias_in_query_supports(self):
        self.assertTrue(agent._doc_supports(
            "隔夜菜能吃吗", ["隔夜菜"], [], "剩饭菜与家庭食品安全", "",
            {"aliases": ["隔夜菜", "剩菜"]},
        ))

    def test_generic_term_alone_does_not_support(self):
        self.assertFalse(agent._doc_supports(
            "地中海饮食靠谱吗", ["饮食"], [], "维生素B2营养知识", "维生素B2参与能量代谢。", {},
        ))

    def test_nutrient_name_supports(self):
        self.assertTrue(agent._doc_supports(
            "钙每天要补多少", ["钙"], ["钙"], "钙营养知识", "", {},
        ))


class KeywordGateTests(unittest.TestCase):
    def test_generic_only_match_is_dropped(self):
        db = _RoutingDb(keyword_rows=[
            _keyword_row(title="维生素B2营养知识", content="饮食要均衡。"),
        ])
        items = agent._search_knowledge("地中海饮食靠谱吗", 5, db)
        self.assertEqual(items, [])

    def test_specific_match_is_kept(self):
        db = _RoutingDb(keyword_rows=[_keyword_row()])
        items = agent._search_knowledge("高血压怎么吃", 5, db)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "高血压人群膳食要点")


class HybridGateTests(unittest.TestCase):
    def test_weak_vector_without_support_is_no_hit(self):
        db = _RoutingDb(hybrid_rows=[
            _hybrid_row(title="维生素B2营养知识", content="维生素B2参与能量代谢。", sim=0.51),
        ])
        items, method, diag = _hybrid("地中海饮食靠谱吗", db)
        self.assertEqual(items, [])
        self.assertEqual(method, "no_hit")
        self.assertGreaterEqual(diag["rejected"], 1)

    def test_strong_similarity_is_kept(self):
        db = _RoutingDb(hybrid_rows=[
            _hybrid_row(title="维生素B2营养知识", content="维生素B2参与能量代谢。", sim=0.70),
        ])
        items, method, _ = _hybrid("地中海饮食靠谱吗", db)
        self.assertEqual(method, "hybrid_rrf")
        self.assertEqual(len(items), 1)
        self.assertAlmostEqual(items[0].vector_similarity, 0.70)

    def test_literal_support_overrides_low_similarity(self):
        db = _RoutingDb(hybrid_rows=[_hybrid_row(sim=0.56)])
        items, method, _ = _hybrid("高血压人群怎么吃", db)
        self.assertEqual(method, "hybrid_rrf")
        self.assertEqual(len(items), 1)

    def test_all_rejected_falls_back_to_keyword(self):
        db = _RoutingDb(
            hybrid_rows=[_hybrid_row(title="维生素B2营养知识", content="无关", sim=0.51)],
            keyword_rows=[_keyword_row(doc_id=2)],
        )
        items, method, _ = _hybrid("高血压怎么吃", db)
        self.assertEqual(method, "keyword_fallback")
        self.assertEqual([i.doc_id for i in items], ["2"])

    def test_all_rejected_and_empty_fallback_is_no_hit(self):
        db = _RoutingDb(hybrid_rows=[
            _hybrid_row(title="维生素B2营养知识", content="无关", sim=0.51),
        ])
        items, method, _ = _hybrid("地中海饮食靠谱吗", db)
        self.assertEqual(items, [])
        self.assertEqual(method, "no_hit")

    def test_function_missing_applies_gate(self):
        db = _RoutingDb(fail_hybrid=True)
        items, method, diag = _hybrid("地中海饮食靠谱吗", db)
        self.assertEqual(items, [])
        self.assertEqual(method, "func_missing")
        self.assertTrue(db.rolled_back)
        self.assertEqual(diag["gate"]["enabled"], True)


if __name__ == "__main__":
    unittest.main()
