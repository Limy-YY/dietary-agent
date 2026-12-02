# -*- coding: utf-8 -*-
"""IMP-088 · 食材成分在 Agent 材料/引用/报告过滤中的回归。"""
import unittest
from unittest.mock import patch

import agent
import citations

FOOD_CONTENT = (
    "菠菜（每 100g 可食部，生重）：能量 27.7 kcal；蛋白质 2.6 g；"
    "铁 2.9 mg；钙 66 mg。数据质量：approx（估算）。"
)
FOOD_PAYLOAD = {
    "food_id": "CN-473",
    "name": "菠菜",
    "basis": "per_100g_edible",
    "headline": "菠菜（每 100g 可食部，生重）",
    "edible_portion_pct": 89.0,
    "data_quality": "approx",
    "source_url": "https://nlc.chinanutri.cn/fq/foodinfo/473.html",
    "iron_mg": 2.9,
    "calcium_mg": 66.0,
}


def _food_item():
    return {
        "doc_id": "food:CN-473",
        "title": "食材成分：菠菜",
        "content": FOOD_CONTENT,
        "source": "中国食物成分查询平台",
        "source_id": "CN-473",
        "source_url": "https://nlc.chinanutri.cn/fq/foodinfo/473.html",
        "category": "食材成分",
        "kind": "food",
        "food": FOOD_PAYLOAD,
    }


class FoodMaterialTests(unittest.TestCase):
    def test_material_source_and_food_payload(self):
        material, sources, docs = agent._rag_material(
            [_food_item()], query="菠菜含多少铁"
        )
        self.assertIn("[1] 标题：食材成分：菠菜", material)
        self.assertIn("铁 2.9 mg", material)
        self.assertEqual(sources[0]["kind"], "food")
        self.assertEqual(sources[0]["food"]["food_id"], "CN-473")
        self.assertEqual(sources[0]["fallback_quote"]["match"], "food")
        self.assertTrue(
            sources[0]["fallback_quote"]["quote"].startswith(FOOD_PAYLOAD["headline"])
        )
        self.assertIn("铁 2.9 mg", sources[0]["fallback_quote"]["quote"])
        self.assertNotIn("content", sources[0])
        self.assertNotIn("doc_id", sources[0])
        self.assertEqual(docs["1"]["segments"], [])
        self.assertEqual(docs["1"]["content"], FOOD_CONTENT)

    def test_refine_food_quote(self):
        _, sources, docs = agent._rag_material([_food_item()], query="菠菜含多少铁")
        out = citations.refine_sources(
            sources, docs, "菠菜每 100g 含铁约 2.9 mg[1]。", "菠菜含多少铁"
        )
        quote = out[0]["quotes"][0]
        self.assertEqual(quote["match"], "food")
        self.assertTrue(quote["quote"].startswith(FOOD_PAYLOAD["headline"]))
        self.assertIn("铁 2.9 mg", quote["quote"])
        self.assertEqual(quote["locator"], "每 100g 可食部")
        self.assertIn(quote["quote"], docs["1"]["content"])


class RagItemsTests(unittest.TestCase):
    def test_food_only_is_kept(self):
        items = agent._rag_items({"method": "food_only", "items": [_food_item()]})
        self.assertEqual([i["kind"] for i in items], ["food"])

    def test_no_hit_still_drops_docs(self):
        doc = {"title": "铁营养知识", "content": "x", "kind": "doc"}
        self.assertEqual(agent._rag_items({"method": "no_hit", "items": [doc]}), [])

    def test_no_hit_keeps_food_for_defense(self):
        items = agent._rag_items({"method": "no_hit", "items": [_food_item()]})
        self.assertEqual(len(items), 1)


class ReportFilterTests(unittest.TestCase):
    def test_goal_knowledge_drops_food(self):
        doc = {"title": "减脂饮食", "content": "控制总能量。", "kind": "doc"}
        result = {"method": "hybrid_rrf", "items": [_food_item(), doc]}
        with patch.object(agent.bc, "rag_query", return_value=result), \
                patch.object(agent, "_rag_material", return_value=("ok", [], {})) as material:
            agent._goal_knowledge({"goal_code": "fat_loss"})
        passed = material.call_args.args[0]
        self.assertEqual([i["kind"] for i in passed], ["doc"])


class ToolTextTests(unittest.TestCase):
    def test_tool_description_no_false_composition_claim(self):
        desc = next(
            t["function"]["description"]
            for t in agent._TOOLS
            if t["function"]["name"] == "search_nutrition_knowledge"
        )
        self.assertNotIn("中国食物成分表", desc)
        self.assertIn("每 100g", desc)


if __name__ == "__main__":
    unittest.main()
