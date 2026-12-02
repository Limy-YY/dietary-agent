import unittest
from unittest.mock import patch

import agent
import conversation_state as cs


class SuggestionTests(unittest.TestCase):
    """B1 快捷追问必须跟「本轮做了什么」相关，而不是匹配回复里的某个词。"""

    def setUp(self):
        cs.clear_for_tests()

    def test_nutrition_answer_mentioning_profile_does_not_offer_profile_build(self):
        # 旧实现：正文出现「档案」→ 推「现在建档」，已建档用户被反复要求建档。
        result = {"narration": "结合你的档案来看，钙对大多数成年人每天 800mg 比较稳妥。", "blocks": []}
        s = agent._suggestions(result, {"kind": "rag_qa", "has_profile": True})
        self.assertNotIn("现在建档", s)
        self.assertIn("按我的情况排三餐", s)

    def test_analysis_chip_only_when_a_plan_exists(self):
        result = {"narration": "钙的参考量大概是每天 800mg。", "blocks": []}
        no_plan = agent._suggestions(result, {"kind": "rag_qa", "has_profile": True, "has_plan": False})
        self.assertNotIn("看看营养分析", no_plan)

        with_plan = agent._suggestions(result, {"kind": "rag_qa", "has_profile": True, "has_plan": True})
        self.assertIn("看看营养分析", with_plan)

    def test_unknown_turn_context_never_assumes_missing_profile(self):
        s = agent._suggestions({"text": "好的。", "blocks": []}, None)
        self.assertNotIn("现在建档", s)

    def test_chat_without_profile_does_not_assume_profile_request(self):
        # 分类器抖动时营养问答可能落到 chat；兜底不再默认推「现在建档」。
        s = agent._suggestions({"text": "你好", "blocks": []}, {"kind": "chat", "has_profile": False})
        self.assertNotIn("现在建档", s)
        self.assertIn("按我的情况排三餐", s)

    def test_profile_build_asking_for_missing_fields_does_not_loop_on_build(self):
        result = {"text": "建档还差这些信息：年龄、身高。补充后我再为你建档配餐。", "blocks": []}
        s = agent._suggestions(result, {"kind": "profile_build", "has_profile": False})
        self.assertNotIn("现在建档", s)

    def test_candidate_meal_card_offers_swap_and_confirm(self):
        result = {"blocks": [{"type": "meal_card", "status": "candidates"}]}
        self.assertEqual(
            agent._suggestions(result, {"kind": "plan_day", "has_profile": True}),
            ["换一道菜", "确认这份方案", "看看营养分析"],
        )

    def test_fixed_meal_card_does_not_offer_confirm(self):
        result = {"blocks": [{"type": "meal_card", "status": "fixed"}]}
        s = agent._suggestions(result, {"kind": "confirm", "has_profile": True})
        self.assertNotIn("确认这份方案", s)
        self.assertIn("生成膳食报告", s)

    def test_report_block_offers_report_next_steps(self):
        result = {"blocks": [{"type": "report"}]}
        s = agent._suggestions(result, {"kind": "report", "has_profile": True})
        self.assertIn("看看食材清单", s)

    def test_quick_actions_block_does_not_stack_duplicate_chips(self):
        result = {"blocks": [{"type": "quick_actions"}]}
        self.assertEqual(agent._suggestions(result, {"kind": "chat", "has_profile": True}), [])

    def test_profile_build_success_marks_profile_present(self):
        profile = {
            "gender": "女", "age": 28, "height_cm": 165,
            "weight_kg": 55, "goal_code": "fat_loss", "allergies": [],
        }
        intent = {
            "intent": "profile_build",
            "profile": {
                "gender": "女", "age": 28, "height_cm": 165,
                "weight_kg": 55, "goal_code": "fat_loss",
            },
        }
        with patch.object(agent, "_load_profile", side_effect=[None, profile]), \
             patch.object(agent, "classify", return_value=intent), \
             patch.object(agent.bc, "upsert_profile", return_value={}), \
             patch.object(agent, "_agent_loop",
                          return_value={"narration": "已经按你的档案建好了。", "blocks": []}):
            result = agent.run("u", "我 28 岁，女，165cm，55kg，想减脂", None, conversation_id="c")

        self.assertNotIn("现在建档", result["suggestions"])
        self.assertIn("按我的档案排今天三餐", result["suggestions"])


if __name__ == "__main__":
    unittest.main()
