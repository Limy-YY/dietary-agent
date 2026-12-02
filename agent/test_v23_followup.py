import unittest
from unittest.mock import patch

import agent
import conversation_state as cs


def _result(blocks=None, text="", narration=None, sections=None):
    return {
        "blocks": blocks or [],
        "text": text,
        "narration": narration,
        "sections": sections or [],
    }


class FollowupFilterTests(unittest.TestCase):
    """LLM 产出必须经过状态/能力/医疗/重复过滤，不足 2 条视为失败。"""

    def test_valid_items_pass(self):
        raw = {"suggestions": ["经期缺铁怎么补", "维C和铁怎么搭配", "按我的情况排三餐"]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=[])
        self.assertEqual(out, ["经期缺铁怎么补", "维C和铁怎么搭配", "按我的情况排三餐"])

    def test_object_items_are_supported(self):
        raw = {"suggestions": [{"text": "经期缺铁怎么补"}, {"label": "维C和铁怎么搭配"}]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=[])
        self.assertEqual(out, ["经期缺铁怎么补", "维C和铁怎么搭配"])

    def test_dedupe_prev_and_user_message(self):
        raw = {"suggestions": ["经期缺铁怎么补", "经期缺铁怎么补", "缺铁吃什么",
                               "维C和铁怎么搭配", "还有哪些含铁食物"]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=["经期缺铁怎么补"])
        self.assertEqual(out, ["维C和铁怎么搭配", "还有哪些含铁食物"])

    def test_length_bounds_and_short_result(self):
        raw = {"suggestions": ["短", "这是一个明显超过二十四个汉字长度限制的追问示例句子需要被丢弃", "维C和铁怎么搭配"]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=[])
        self.assertEqual(out, [])  # 过滤后不足 2 条

    def test_build_chip_filtered_when_profile_exists(self):
        raw = {"suggestions": ["现在建档", "经期缺铁怎么补", "维C和铁怎么搭配"]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=[])
        self.assertNotIn("现在建档", out)

    def test_plan_chips_filtered_without_plan(self):
        raw = {"suggestions": ["看看营养分析", "确认这份方案", "经期缺铁怎么补", "维C和铁怎么搭配"]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=[])
        self.assertNotIn("看看营养分析", out)
        self.assertNotIn("确认这份方案", out)

    def test_first_turn_meal_card_counts_as_plan(self):
        # 首轮生成方案时 has_plan=False，但已有 meal_card，不能误杀动作类追问。
        blocks = [{"type": "meal_card", "status": "candidates", "slots": []}]
        raw = {"suggestions": ["看看营养分析", "确认这份方案", "换一道菜"]}
        out = agent._filter_suggestions(
            raw, result=_result(blocks=blocks),
            turn={"kind": "report", "has_profile": True, "has_plan": False},
            user_message="看看方案", prev_suggestions=[])
        self.assertEqual(len(out), 3)

    def test_fixed_card_blocks_confirm_and_swap(self):
        blocks = [{"type": "meal_card", "status": "fixed", "slots": []}]
        raw = {"suggestions": ["确认这份方案", "把这天的午餐换一份", "看看营养分析", "生成膳食报告"]}
        out = agent._filter_suggestions(
            raw, result=_result(blocks=blocks),
            turn={"kind": "explain", "has_profile": True, "has_plan": True},
            user_message="为什么这样搭", prev_suggestions=[])
        self.assertNotIn("确认这份方案", out)
        self.assertNotIn("把这天的午餐换一份", out)
        self.assertEqual(len(out), 2)

    def test_banned_medical_capability_internal(self):
        raw = {"suggestions": ["缺铁怎么治疗", "帮我下单买铁剂", "看看 meal_plan_id",
                               "经期缺铁怎么补", "维C和铁怎么搭配"]}
        out = agent._filter_suggestions(
            raw, result=_result(), turn={"kind": "rag_qa", "has_profile": True, "has_plan": False},
            user_message="缺铁吃什么", prev_suggestions=[])
        self.assertEqual(out, ["经期缺铁怎么补", "维C和铁怎么搭配"])


class FollowupSkipTests(unittest.TestCase):
    def test_non_text_kind_is_skipped(self):
        self.assertTrue(agent.followup_skipped(
            _result(text="已生成方案"), user_message="排今天三餐",
            turn={"kind": "plan_day", "has_profile": True, "has_plan": True}))

    def test_chat_is_not_skipped(self):
        # 分类器抖动时 rag_qa 可能落到 chat；仍应走 LLM 追问。
        self.assertFalse(agent.followup_skipped(
            _result(narration={"messages": [{"role": "user", "content": "资料"}]}),
            user_message="铁每天吃多少合适",
            turn={"kind": "chat", "has_profile": False, "has_plan": False}))

    def test_chat_fallback_does_not_promise_profile_build(self):
        out = agent._suggestions(_result(), {"kind": "chat", "has_profile": False})
        self.assertNotIn("现在建档", out)

    def test_quick_actions_is_skipped(self):
        self.assertTrue(agent.followup_skipped(
            _result(blocks=[{"type": "quick_actions"}], narration={"messages": []}),
            user_message="确认方案", turn={"kind": "report", "has_profile": True, "has_plan": True}))

    def test_silent_is_skipped(self):
        self.assertTrue(agent.followup_skipped(
            _result(narration={"messages": []}), silent=True, user_message="缺铁吃什么",
            turn={"kind": "rag_qa", "has_profile": True, "has_plan": False}))

    def test_short_error_text_is_skipped(self):
        self.assertTrue(agent.followup_skipped(
            _result(text="生成失败：连接不可达"), user_message="缺铁吃什么",
            turn={"kind": "rag_qa", "has_profile": True, "has_plan": False}))

    def test_explain_with_sections_is_not_skipped(self):
        self.assertFalse(agent.followup_skipped(
            _result(text="搭配依据已经整理好了，分节如下。",
                    sections=[{"title": "好在哪", "points": ["蛋白充足"]}]),
            user_message="为什么这样搭",
            turn={"kind": "explain", "has_profile": True, "has_plan": True}))

    def test_explain_without_plan_is_skipped(self):
        self.assertTrue(agent.followup_skipped(
            _result(text="现在还没有配好的方案，我暂时没有可解释的依据。"),
            user_message="为什么这样搭",
            turn={"kind": "explain", "has_profile": True, "has_plan": False}))


class FollowupGenerateTests(unittest.TestCase):
    def setUp(self):
        cs.clear_for_tests()

    def _turn(self):
        return {"kind": "rag_qa", "has_profile": True, "has_plan": False}

    def test_disabled_returns_empty(self):
        with patch.object(agent.config, "FOLLOWUP_LLM_ENABLED", False):
            self.assertEqual(agent.build_suggestions("缺铁吃什么", _result(narration={"messages": []}),
                                                     self._turn()), [])

    def test_no_llm_returns_empty(self):
        with patch.object(agent, "_llm", return_value=None):
            self.assertEqual(agent.build_suggestions("缺铁吃什么", _result(narration={"messages": []}),
                                                     self._turn()), [])

    def test_llm_json_called_with_budget_and_prompt(self):
        result = _result(narration={"messages": [
            {"role": "user", "content": "问题：缺铁吃什么\n资料：红肉含铁高"}]})
        with patch.object(agent, "_llm", return_value=object()), \
             patch.object(agent, "_llm_json", return_value={
                 "suggestions": ["经期缺铁怎么补", "维C和铁怎么搭配"]}) as llm_json:
            out = agent.build_suggestions("缺铁吃什么", result, self._turn(),
                                          history=[{"role": "user", "content": "前一轮"}],
                                          prev_suggestions=["旧建议"])
        self.assertEqual(out, ["经期缺铁怎么补", "维C和铁怎么搭配"])
        llm_json.assert_called_once()
        kwargs = llm_json.call_args.kwargs
        self.assertEqual(kwargs["max_tokens"], agent.config.FOLLOWUP_MAX_TOKENS)
        self.assertEqual(kwargs["timeout"], agent.config.FOLLOWUP_LLM_TIMEOUT_S)
        prompt = llm_json.call_args.args[1]
        for needle in ("缺铁吃什么", "红肉含铁高", "上一轮已推荐", "旧建议", "kind=rag_qa"):
            self.assertIn(needle, prompt)

    def test_llm_json_exception_returns_empty(self):
        with patch.object(agent, "_llm", return_value=object()), \
             patch.object(agent, "_llm_json", side_effect=RuntimeError("boom")), \
             patch.object(agent.logger, "warning"):
            self.assertEqual(agent.build_suggestions("缺铁吃什么", _result(narration={"messages": []}),
                                                     self._turn()), [])


class FollowupRunContextTests(unittest.TestCase):
    def setUp(self):
        cs.clear_for_tests()

    def test_run_exposes_turn_and_prev(self):
        with patch.object(agent, "_run", return_value={"text": "hi", "blocks": []}):
            first = agent.run("u", "hi", conversation_id="c")
        self.assertIn("_suggestions_context", first)
        self.assertIn("turn", first["_suggestions_context"])
        self.assertEqual(first["_suggestions_context"]["prev_suggestions"], [])

        agent.remember_suggestions("u", "c", ["上一轮追问A", "上一轮追问B"])
        with patch.object(agent, "_run", return_value={"text": "hi", "blocks": []}):
            second = agent.run("u", "hi", conversation_id="c")
        self.assertEqual(second["_suggestions_context"]["prev_suggestions"],
                         ["上一轮追问A", "上一轮追问B"])


if __name__ == "__main__":
    unittest.main()
