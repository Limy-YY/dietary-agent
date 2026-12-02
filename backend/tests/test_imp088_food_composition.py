# -*- coding: utf-8 -*-
"""IMP-088 · 食材每 100g 成分召回回归（离线 fake DB，不依赖真实库）。"""
import unittest
from unittest.mock import patch

from app.routers.agent import (
    _match_foods,
    _search_food_composition,
    rag_query,
)
from app.schemas.agent import RagItem, RagQueryRequest


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _Db:
    def __init__(self, rows):
        self.rows = rows
        self.sql = ""

    def execute(self, statement, params=None):
        self.sql = str(statement)
        return _Rows(self.rows)

    def rollback(self):
        pass


def _row(name="菠菜", food_id="CN-473", aliases=None, micro=None, **kw):
    row = {
        "food_id": food_id,
        "name": name,
        "aliases": list(aliases or []),
        "category": "蔬菜",
        "state": "生",
        "edible_portion_pct": 89.0,
        "energy_kcal": 27.7,
        "protein_g": 2.6,
        "fat_g": 0.3,
        "carbohydrate_g": 4.5,
        "fiber_g": 2.2,
        "sodium_mg": 85.2,
        "potassium_mg": 311.0,
        "calcium_mg": 66.0,
        "magnesium_mg": 58.0,
        "cholesterol_mg": 0.0,
        "sfa_g": 0.1,
        "micro_nutrients": {
            "iron_mg": 2.9,
            "zinc_mg": 0.85,
            "selenium_ug": 1.0,
            "vitamin_a_ug": 243.3,
            "vitamin_c_mg": 32.0,
        } if micro is None else micro,
        "allergens": [],
        "allergen_status": "未核查",
        "purine_level": None,
        "data_quality": "approx",
        "source_url": "https://nlc.chinanutri.cn/fq/foodinfo/473.html",
        "source_name": "中国食物成分查询平台",
    }
    row.update(kw)
    return row


class FoodMatchTests(unittest.TestCase):
    def test_matches_name(self):
        db = _Db([_row()])
        self.assertEqual([r["name"] for r in _match_foods("菠菜含多少铁", db)], ["菠菜"])

    def test_matches_alias(self):
        db = _Db([_row(name="白菜薹", food_id="CN-453", aliases=["菜心", "菜薹"])])
        self.assertEqual([r["name"] for r in _match_foods("菜心含钙多少", db)], ["白菜薹"])

    def test_generic_alias_not_matched(self):
        db = _Db([_row(name="精盐", food_id="CN-1510", aliases=["食盐", "盐"])])
        self.assertEqual(_match_foods("每天盐吃多少", db), [])

    def test_dish_suffix_skipped(self):
        db = _Db([_row(name="鸡蛋", food_id="CN-990")])
        self.assertEqual(_match_foods("鸡蛋羹的营养", db), [])

    def test_cooking_verb_skipped(self):
        db = _Db([_row()])
        self.assertEqual(_match_foods("菠菜怎么炒", db), [])

    def test_multiple_foods(self):
        db = _Db([
            _row(),
            _row(name="豆腐", food_id="CN-342", energy_kcal=82.0),
        ])
        names = [r["name"] for r in _match_foods("菠菜和豆腐能一起吃吗", db)]
        self.assertEqual(names, ["菠菜", "豆腐"])

    def test_no_food(self):
        self.assertEqual(_match_foods("地中海饮食靠谱吗", _Db([_row()])), [])

    def test_non_food_context_skipped(self):
        db = _Db([_row(name="苹果", food_id="CN-613")])
        self.assertEqual(_match_foods("苹果手机值得买吗", db), [])
        self.assertEqual(_match_foods("苹果多少钱", db), [])

    def test_exact_food_name_allowed(self):
        db = _Db([_row(name="苹果", food_id="CN-613")])
        self.assertEqual([r["name"] for r in _match_foods("苹果", db)], ["苹果"])

    def test_limit(self):
        db = _Db([
            _row(),
            _row(name="豆腐", food_id="CN-342"),
            _row(name="牛奶", food_id="CN-916"),
        ])
        self.assertEqual(len(_match_foods("菠菜豆腐牛奶有什么营养", db, limit=2)), 2)


class FoodItemTests(unittest.TestCase):
    def test_food_item_shape(self):
        items = _search_food_composition("菠菜含多少铁", _Db([_row()]))
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.kind, "food")
        self.assertEqual(item.doc_id, "food:CN-473")
        self.assertEqual(item.source_id, "CN-473")
        self.assertIn("每 100g 可食部，生重", item.content)
        self.assertIn("铁 2.9 mg", item.content)
        self.assertIn("approx（估算）", item.content)
        self.assertEqual(item.food["data_quality"], "approx")
        self.assertEqual(item.food["iron_mg"], 2.9)
        self.assertEqual(item.food["headline"], "菠菜（每 100g 可食部，生重）")
        self.assertIn(item.food["headline"], item.content)
        self.assertIn("宏量：", item.content)
        self.assertIn("矿物质与维生素：", item.content)
        self.assertTrue(item.food["display"])
        self.assertEqual(
            {d["group"] for d in item.food["display"]}, {"macro", "micro"}
        )
        self.assertIn("锌", [d["label"] for d in item.food["display"]])
        self.assertEqual(item.food["missing"], [])
        self.assertEqual(item.food["missing_labels"], [])

    def test_null_not_zero(self):
        micro = {"iron_mg": 2.9}  # 缺锌/硒/维A/维C
        items = _search_food_composition("菠菜含多少铁", _Db([_row(micro=micro)]))
        content = items[0].content
        self.assertNotIn("锌 0", content)
        self.assertIn("部分营养素未测定", content)
        self.assertIsNone(items[0].food["zinc_mg"])
        self.assertIn("锌", items[0].food["missing_labels"])
        self.assertNotIn("锌", [d["label"] for d in items[0].food["display"]])

    def test_non_raw_state_labeled(self):
        items = _search_food_composition(
            "豆浆有什么营养", _Db([_row(name="豆浆", food_id="CN-338", state="液态即饮")])
        )
        self.assertIn("液态即饮", items[0].content)
        self.assertNotIn("生重", items[0].content)


class RagQueryMergeTests(unittest.TestCase):
    def _call(self, foods, refs, docs, top_k=5):
        req = RagQueryRequest(query="菠菜含多少铁", top_k=top_k)
        with patch("app.routers.agent._search_hybrid", return_value=(docs, "hybrid_rrf", {})), \
                patch("app.routers.agent._search_food_composition", return_value=foods), \
                patch("app.routers.agent._search_nutrient_reference", return_value=refs):
            return rag_query(req, _Db([]))

    @staticmethod
    def _food():
        return RagItem(doc_id="food:CN-473", title="食材成分：菠菜", content="x", kind="food")

    @staticmethod
    def _ref():
        return RagItem(title="营养参考值：铁", content="y", kind="reference")

    def test_food_only_method(self):
        resp = self._call([self._food()], [], [])
        self.assertEqual(resp.data.method, "food_only")
        self.assertEqual(resp.data.diag["food_hits"], 1)

    def test_food_reference_only_method(self):
        resp = self._call([self._food()], [self._ref()], [])
        self.assertEqual(resp.data.method, "food_reference_only")
        self.assertEqual(resp.data.diag["reference_hits"], 1)

    def test_docs_keep_hybrid_method(self):
        doc = RagItem(title="铁营养知识", content="z", kind="doc")
        resp = self._call([self._food()], [self._ref()], [doc])
        self.assertEqual(resp.data.method, "hybrid_rrf")
        self.assertEqual([i.kind for i in resp.data.items], ["food", "reference", "doc"])

    def test_top_k_truncates(self):
        resp = self._call([self._food()], [self._ref()], [], top_k=1)
        self.assertEqual(len(resp.data.items), 1)
        self.assertEqual(resp.data.items[0].kind, "food")


if __name__ == "__main__":
    unittest.main()
