"""IMP-089：知识库未覆盖时 Agent 的诚实分流回归。"""
import unittest
from unittest.mock import patch

import agent
import conversation_state as cs


class RagItemsTests(unittest.TestCase):
    def test_no_hit_drops_doc_items(self):
        self.assertEqual(agent._rag_items({
            "method": "no_hit",
            "items": [{"kind": "doc", "title": "无关文档"}],
        }), [])

    def test_no_hit_keeps_reference_notice(self):
        items = [{"kind": "notice", "title": "库内暂无参考值"}]
        self.assertEqual(agent._rag_items({"method": "no_hit", "items": items}), items)

    def test_reference_only_is_kept(self):
        items = [{"kind": "reference", "title": "营养参考值"}]
        self.assertEqual(agent._rag_items({"method": "reference_only", "items": items}), items)


class GeneralAdviceTests(unittest.TestCase):
    def test_general_advice_has_no_sources_and_forbids_numbers(self):
        reply = agent._general_advice_reply("地中海饮食靠谱吗", None, None)
        self.assertEqual(reply["sources"], [])
        self.assertEqual(reply["blocks"], [])
        system = reply["narration"]["messages"][0]["content"]
        self.assertIn("不得给出具体数值", system)
        self.assertIn("建议咨询医生", system)
        # 正文不再负责「未收录说明」，改由确定性 suffix 承接
        self.assertNotIn("知识库没有检索到", system)
        self.assertIn("资料情况由系统在正文结束后统一说明", system)
        self.assertIn("250~400", system)
        # suffix 短、以引用块开头，前端会渲染成独立的 blockquote
        self.assertTrue(reply["suffix"].startswith("\n\n> "))
        self.assertIn("知识库暂未收录", reply["suffix"])
        self.assertIn("未引用资料", reply["suffix"])
        self.assertLess(len(reply["suffix"].strip()), 60)
        # P1：医疗免责声明走结构化字段，由代码统一附加
        self.assertEqual(reply["disclaimer"], agent._MEDICAL_DISCLAIMER)
        self.assertNotIn("<", reply["disclaimer"])

    def test_run_rag_qa_no_hit_returns_honest_branch(self):
        cs.clear_for_tests()
        with patch.object(agent, "_load_profile", return_value={}), \
                patch.object(agent, "classify", return_value={"intent": "rag_qa"}), \
                patch.object(agent.bc, "rag_query",
                             return_value={"items": [], "method": "no_hit"}):
            result = agent.run("u", "地中海饮食靠谱吗", conversation_id="c")
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["blocks"], [])
        # 正文（fallback）不再提知识库，说明只在 suffix 里出现一次
        self.assertNotIn("知识库", result["narration"]["fallback"])
        self.assertNotIn("换一个更具体的角度", result["narration"]["fallback"])
        self.assertIn("知识库暂未收录", result["suffix"])
        self.assertTrue(result["suffix"].startswith("\n\n> "))
        self.assertNotIn("[1]", result["narration"]["fallback"])
        # P1：知识库未覆盖也必须带结构化免责声明
        self.assertEqual(result["disclaimer"], agent._MEDICAL_DISCLAIMER)

    def test_tool_summary_forbids_citation_when_no_hit(self):
        with patch.object(agent.bc, "rag_query",
                          return_value={"items": [], "method": "no_hit"}):
            out = agent._tool_exec(
                "search_nutrition_knowledge",
                {"query": "地中海饮食"},
                {"user_id": "u", "state": {}},
            )
        self.assertIn("知识库未覆盖", out["summary"])
        self.assertIn("不要标注来源", out["summary"])


if __name__ == "__main__":
    unittest.main()
