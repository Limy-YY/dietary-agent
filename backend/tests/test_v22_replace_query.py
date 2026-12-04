"""单菜替换的复合食材 query 回归（「牛肉和萝卜」→「白萝卜炖牛肉」）。

覆盖：
- 分词：和/与/无分隔词/做法词/别名「萝卜」
- 全命中优先：同时含牛肉+萝卜的菜排在只含牛肉的菜前面
- 无全命中时退化为部分匹配，并带 partial_match 标记
- 完全无匹配时诊断信息为空，供上层如实告知
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_rule_engine_selftest import GOAL_ROW, MICRO_REFS, dish  # noqa: E402

from app.services.rule_engine import PlanRequest, Profile, compute_targets  # noqa: E402
from app.services.rule_engine.local_edit import (  # noqa: E402
    generation_dishes,
    parse_dish_query,
    replace_dish_candidates,
    replace_dish_candidates_detailed,
)
from app.services.rule_engine.models import DishPortion  # noqa: E402

_MICRO = {
    "calcium": 30.0, "iron": 1.0, "zinc": 1.0,
    "vitamin_a": 40.0, "vitamin_b1": 0.1, "vitamin_b2": 0.1, "vitamin_c": 10.0,
}


def dishes():
    return [
        dish("T-RICE", "米饭", "主食", 232, 4.4, 0.6, 51.5, 2, 0, 0, _MICRO,
             ingredients=["大米"]),
        dish("T-PORK", "青椒洋葱炒猪肉", "畜禽肉类", 220, 20, 10, 8, 300, 5, 1, _MICRO,
             ingredients=["猪里脊", "青椒", "洋葱", "橄榄油", "精盐"], method="快炒"),
        dish("T-BEEF-RADISH", "白萝卜炖牛肉", "畜禽肉类", 160, 20, 4, 8, 300, 2, 0.8, _MICRO,
             ingredients=["牛肉", "白萝卜", "姜"], method="炖"),
        dish("T-BEEF-POTATO", "牛肉炖土豆", "畜禽肉类", 240, 22, 6, 20, 320, 2, 0.8, _MICRO,
             ingredients=["牛肉", "土豆", "姜"], method="炖"),
        dish("T-CARROT-BEEF", "胡萝卜炖牛肉", "畜禽肉类", 150, 18, 5, 8, 300, 2, 0.8, _MICRO,
             ingredients=["牛肉", "胡萝卜", "姜"], method="炖"),
        dish("T-VEG", "清炒西葫芦", "蔬菜类", 80, 2, 4, 6, 150, 4, 0.8, _MICRO,
             ingredients=["西葫芦", "橄榄油", "精盐"], method="快炒"),
        _disabled(dish("T-BEEF-DISABLED", "番茄胡萝卜牛肉汤", "汤羹", 150, 15, 4, 8, 300, 1, 0.8,
                       _MICRO, ingredients=["牛肉", "番茄", "胡萝卜"], method="汤煮")),
    ]


def _disabled(item):
    item.is_generation_enabled = False
    return item


class ReplaceQueryTests(unittest.TestCase):
    def setUp(self):
        self.dishes = dishes()
        targets = compute_targets(
            Profile(allergies=[]), GOAL_ROW, MICRO_REFS,
            PlanRequest(start_date="2026-12-04", end_date="2026-12-04"),
        )
        self.targets = targets
        self.target = targets.meal_targets["午"]
        self.old = [
            DishPortion(self.dishes[0], 1.25),
            DishPortion(self.dishes[1], 1),
            DishPortion(self.dishes[5], 1),
        ]

    def test_parse_compound_queries(self):
        self.assertEqual(parse_dish_query("牛肉和萝卜", self.dishes), ["牛肉", "萝卜"])
        self.assertEqual(parse_dish_query("牛肉、萝卜", self.dishes), ["牛肉", "萝卜"])
        self.assertEqual(parse_dish_query("牛肉萝卜", self.dishes), ["牛肉", "萝卜"])
        self.assertEqual(parse_dish_query("牛肉炖萝卜", self.dishes), ["牛肉", "萝卜"])
        self.assertEqual(parse_dish_query("白萝卜炖牛肉", self.dishes), ["白萝卜", "牛肉"])
        self.assertEqual(parse_dish_query("萝卜", self.dishes), ["萝卜"])
        self.assertEqual(parse_dish_query("牛肉榴莲", self.dishes), ["牛肉", "榴莲"])
        self.assertEqual(
            parse_dish_query("把青椒洋葱炒猪肉换成牛肉萝卜", self.dishes),
            ["牛肉", "萝卜"],
        )
        self.assertEqual(parse_dish_query("鱼", self.dishes), ["鱼"])
        self.assertEqual(parse_dish_query("炒", self.dishes), ["炒"])
        self.assertEqual(parse_dish_query("", self.dishes), [])

    def test_full_match_prefers_beef_and_radish(self):
        for query in ("牛肉和萝卜", "牛肉萝卜", "牛肉炖萝卜"):
            with self.subTest(query=query):
                pool = replace_dish_candidates(
                    self.old, self.dishes[1].dish_id, self.dishes,
                    self.target, self.targets, query=query,
                )
                self.assertTrue(pool, query)
                names = [p.facts.name for p in pool[0].portions]
                self.assertIn("白萝卜炖牛肉", names, query)

    def test_partial_match_is_annotated(self):
        pool, diag = replace_dish_candidates_detailed(
            self.old, self.dishes[1].dish_id, self.dishes,
            self.target, self.targets, query="牛肉榴莲",
        )
        self.assertTrue(pool)
        self.assertTrue(all("partial_match" in c.reason_codes for c in pool))
        self.assertEqual(diag["query_terms"], ["牛肉", "榴莲"])
        self.assertEqual(diag["matched_dishes"], [])
        self.assertIn("白萝卜炖牛肉", diag["partial_dishes"])

    def test_eligible_only_excludes_disabled_dishes(self):
        enabled = generation_dishes(self.dishes)
        self.assertNotIn("T-BEEF-DISABLED", {d.dish_id for d in enabled})
        all_pool = replace_dish_candidates(
            self.old, self.dishes[1].dish_id, self.dishes,
            self.target, self.targets, query="牛肉", eligible_only=False,
        )
        eligible_pool = replace_dish_candidates(
            self.old, self.dishes[1].dish_id, self.dishes,
            self.target, self.targets, query="牛肉", eligible_only=True,
        )
        self.assertIn("番茄胡萝卜牛肉汤",
                      {p.facts.name for c in all_pool for p in c.portions})
        self.assertNotIn("番茄胡萝卜牛肉汤",
                         {p.facts.name for c in eligible_pool for p in c.portions})

    def test_no_match_reports_empty_diagnostics(self):
        pool, diag = replace_dish_candidates_detailed(
            self.old, self.dishes[1].dish_id, self.dishes,
            self.target, self.targets, query="榴莲",
        )
        self.assertEqual(pool, [])
        self.assertEqual(diag["query_terms"], ["榴莲"])
        self.assertEqual(diag["matched_dishes"], [])
        self.assertEqual(diag["partial_dishes"], [])


if __name__ == "__main__":
    unittest.main()
