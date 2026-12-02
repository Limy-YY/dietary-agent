# -*- coding: utf-8 -*-
"""引用摘录匹配回归：切段、claim、occurrence、reference 与兜底。"""
import unittest

import agent
import citations

IRON = (
    "名称：铁\n"
    "类别：矿物质\n"
    "主要功能：构成血红蛋白和肌红蛋白，参与氧运输和储存。\n"
    "可能的缺乏表现：缺铁性贫血可能出现乏力、虚弱、面色苍白、活动后气短。\n"
    "常见食物来源：红肉和动物肝脏、贝类、禽肉和鱼类、豆类和豆腐、深绿色叶菜。\n"
    "相互作用与注意事项：维生素C可显著促进非血红素铁吸收。；"
    "浓茶、咖啡中的多酚会抑制非血红素铁吸收。；铁过量同样有害，不应仅凭疲劳自行补铁。\n"
    "这些表现并非该营养素缺乏所特有，不能依据单个症状自行判断缺乏。\n"
    "【补充资料：吸收与高风险人群】\n"
    "影响吸收、利用或摄入的因素：浓茶、咖啡中的多酚会抑制非血红素铁吸收。\n"
    "摄入不足或缺乏风险较高的人群：月经量大的女性、孕妇、素食者。\n"
    "参考资料：Iron Fact Sheet https://ods.od.nih.gov/x"
)

HYPERTENSION = (
    "控盐是第一位的：每天食盐不超过 5 克，酱油、蚝油、鸡精、腌菜里的钠都要算进去。"
    "日常可以按 DASH 思路吃，用钾多的天然食物对冲钠。"
    "但富钾是有前提的：合并肾功能不全、血钾偏高，或正在吃保钾利尿剂的人，"
    "富钾食物和低钠盐要先问医生。"
    "少吃加工肉和咸菜，少喝酒，体重超标的先减 5%～10%，收缩压往往就跟着下来。"
)


class CitationQuoteTests(unittest.TestCase):
    def test_nutrient_segment_prefers_absorption(self):
        segments = citations.split_source_segments(IRON, "doc")
        self.assertTrue(segments)
        claim = "浓茶、咖啡会拉低同一餐的铁吸收"
        best = max(
            segments,
            key=lambda s: citations.score_segment(
                claim, "铁吸收", s, {"title": "铁营养知识"}
            ),
        )
        self.assertIn("浓茶", best["quote"])
        self.assertIn("相互作用与注意事项", best["locator"])
        # 免责声明 / 参考资料行不能成为候选
        for seg in segments:
            self.assertNotIn("这些表现并非", seg["quote"])
            self.assertNotIn("参考资料", seg["locator"])

    def test_high_risk_list_is_not_split_into_fragments(self):
        content = (
            "名称：铁\n类别：矿物质\n"
            "摄入不足或缺乏风险较高的人群：月经量较大的女性；孕妇；婴幼儿和青春期人群；"
            "频繁献血者；胃肠道慢性失血者；纯素或素食但搭配不当者；吸收不良者\n"
        )
        segments = citations.split_source_segments(content, "doc")
        high_risk = [s for s in segments if "摄入不足" in s["locator"]]
        self.assertEqual(len(high_risk), 1)
        quote = high_risk[0]["quote"]
        self.assertIn("月经量较大的女性", quote)
        self.assertIn("吸收不良者", quote)
        self.assertNotEqual(quote.strip(), "月经量较大的女性；")

    def test_topic_previous_sentence_window(self):
        segments = citations.split_source_segments(HYPERTENSION, "doc")
        windows = [s for s in segments if "含前句" in s["locator"]]
        self.assertTrue(windows)
        self.assertTrue(any("但富钾是有前提的" in s["quote"] for s in windows))

        best = max(
            segments,
            key=lambda s: citations.score_segment(
                "高血压合并肾病不要自行补钾",
                "高血压能不能多吃香蕉",
                s,
                {"title": "高血压人群膳食要点"},
            ),
        )
        self.assertIn("肾功能不全", best["quote"])

    def test_refine_sources_per_occurrence(self):
        segments = citations.split_source_segments(IRON, "doc")
        sources = [
            {
                "id": 1, "title": "铁营养知识", "source": "NIH ODS",
                "source_id": None, "kind": "doc", "snippet": IRON[:120],
                "fallback_quote": None,
            }
        ]
        docs = {"1": {"content": IRON, "segments": segments, "query_best": None}}
        body = (
            "浓茶和咖啡会影响铁吸收[1]，"
            "所以建议把它们安排在两餐之间[1]。"
        )
        out = citations.refine_sources(sources, docs, body, "铁吸收")
        quotes = out[0]["quotes"]
        self.assertEqual([q["occurrence"] for q in quotes], [1, 2])
        self.assertTrue(all(q["quote"] for q in quotes))
        for q in quotes:
            self.assertIn(q["quote"], IRON)

    def test_reference_uses_headline(self):
        sources = [
            {
                "id": 1, "title": "营养参考值：铁（女）", "source": "中国营养学会",
                "source_id": "DRIs 2023", "kind": "reference",
                "snippet": "RNI 18 mg/天；UL 42 mg/天",
                "fallback_quote": {"quote": "女性（18-29岁）每天 18 mg", "locator": "营养参考值", "match": "reference"},
                "reference": {
                    "headline": "女性（18-29岁）每天 18 mg",
                    "age_group": "18-29", "reference_type": "RNI",
                    "value": 18, "ul": 42, "unit": "mg",
                },
            }
        ]
        out = citations.refine_sources(
            sources, {}, "成年女性每天需要 18 mg 铁[1]。", "铁 女性"
        )
        quote = out[0]["quotes"][0]
        self.assertEqual(quote["match"], "reference")
        self.assertEqual(quote["quote"], "女性（18-29岁）每天 18 mg")

    def test_no_match_falls_back_to_snippet(self):
        sources = [
            {
                "id": 1, "title": "铁营养知识", "source": "NIH ODS",
                "source_id": None, "kind": "doc", "snippet": IRON[:120],
                "fallback_quote": None,
            }
        ]
        docs = {
            "1": {
                "content": IRON,
                "segments": citations.split_source_segments(IRON, "doc"),
                "query_best": None,
            }
        }
        out = citations.refine_sources(
            sources, docs, "今天天气不错[1]。", "天气"
        )
        quote = out[0]["quotes"][0]
        self.assertEqual(quote["match"], "snippet")
        self.assertEqual(quote["quote"], IRON[:120])

    def test_rag_material_does_not_leak_content(self):
        material, sources, docs = agent._rag_material([{
            "doc_id": "15",
            "title": "铁营养知识",
            "content": IRON,
            "source": "NIH ODS",
            "source_id": None,
        }], query="浓茶 咖啡 铁吸收")
        self.assertIn("[1] 标题：铁营养知识", material)
        self.assertNotIn("content", sources[0])
        self.assertNotIn("doc_id", sources[0])
        self.assertTrue(sources[0]["fallback_quote"])
        self.assertEqual(docs["1"]["content"], IRON)


if __name__ == "__main__":
    unittest.main()
