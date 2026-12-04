"""替换失败话术回归：按后端 reason 如实解释，不再编造「忌口/结构」。"""
import unittest
from unittest.mock import patch

import agent
import backend_client as bc


class EditFailureReplyTests(unittest.TestCase):
    def test_no_matching_dish_is_honest(self):
        data = {"reason": "no_matching_dish", "terms": ["牛肉", "萝卜"], "partial": []}
        text = agent._edit_failure_reply(data)
        self.assertIn("没找到", text)
        self.assertIn("牛肉", text)
        self.assertIn("萝卜", text)
        self.assertNotIn("忌口", text)
        ctx = agent._edit_failure_context(data, "raw")
        self.assertIn("严禁编造忌口", ctx)

    def test_partial_match_lists_alternatives(self):
        data = {
            "reason": "partial_match",
            "terms": ["牛肉", "榴莲"],
            "partial": ["白萝卜炖牛肉", "牛肉炖土豆"],
        }
        text = agent._edit_failure_reply(data)
        self.assertIn("没有同时含牛肉、榴莲的菜", text)
        self.assertIn("白萝卜炖牛肉", text)

    def test_meal_type_infeasible_is_honest(self):
        data = {"reason": "meal_type_infeasible", "terms": ["苹果"], "ineligible": ["苹果"]}
        text = agent._edit_failure_reply(data)
        self.assertIn("早餐/加餐", text)
        self.assertIn("苹果", text)
        self.assertNotIn("菜库里没有", text)
        self.assertNotIn("忌口", text)
        ctx = agent._edit_failure_context(data, "raw")
        self.assertIn("餐次不适配", ctx)
        self.assertIn("不得说成菜库里没有", ctx)

    def test_nutrition_reason(self):
        text = agent._edit_failure_reply(
            {"reason": "nutrition_infeasible", "terms": ["牛肉", "萝卜"]}
        )
        self.assertIn("营养", text)
        self.assertNotIn("忌口", text)

    def test_approximate_required_asks_consent(self):
        text = agent._edit_failure_reply(
            {"reason": "approximate_required", "dish_name": "白萝卜炖牛肉"}
        )
        self.assertIn("白萝卜炖牛肉", text)
        self.assertIn("近似", text)
        self.assertNotIn("已换入", text)

    def test_consent_and_decline_matching(self):
        self.assertTrue(agent._approximate_consent("同意"))
        self.assertTrue(agent._approximate_consent("好，按近似来吧"))
        self.assertTrue(agent._approximate_consent("可以"))
        self.assertFalse(agent._approximate_consent("可以帮我排下周的餐吗"))
        self.assertFalse(agent._approximate_consent("不同意"))
        self.assertFalse(agent._approximate_consent("不用了，重新生成这一餐"))
        self.assertTrue(agent._approximate_decline("不用了"))
        self.assertFalse(agent._approximate_decline("不要香菜，换成别的"))

    def test_run_retries_on_consent(self):
        updated = {
            "meal_plan_id": 1, "status": "candidates", "plan_type": "日",
            "start_date": "2026-12-20", "end_date": "2026-12-20",
            "slots": [{
                "meal_slot_id": 10, "slot_date": "2026-12-20", "meal_type": "午",
                "selected_candidate_id": 21,
                "selected_candidate": {
                    "candidate_id": 21,
                    "dishes": [{"name": "白萝卜炖牛肉", "dish_id": "DISH-BEEF"}],
                    "reason_codes": ["macro_range_relaxed"],
                },
            }],
        }
        state = {"_pending_approximate_edit": {
            "payload": {"meal_plan_id": 1, "meal_slot_id": 10},
            "dish_name": "白萝卜炖牛肉",
        }}
        with patch("local_edits.retry_replace", return_value=(updated, "已调整午餐：白萝卜炖牛肉。注意：营养近似结果。")):
            out = agent._run("u", "同意", [], state=state, context={})
        self.assertIn("narration", out)
        self.assertTrue(out["blocks"])
        self.assertNotIn("_pending_approximate_edit", state)

    def test_no_feasible_dish_is_honest(self):
        text = agent._edit_failure_reply({"reason": "no_feasible_dish"})
        self.assertIn("换不进去", text)
        self.assertNotIn("忌口", text)

    def test_unknown_reason_returns_none(self):
        self.assertIsNone(agent._edit_failure_reply({"reason": "unexpected"}))

    def test_tool_exec_ignores_unasked_approximate(self):
        updated = {
            "meal_plan_id": 1, "status": "candidates", "plan_type": "日",
            "start_date": "2026-12-20", "end_date": "2026-12-20",
            "slots": [{
                "meal_slot_id": 10, "slot_date": "2026-12-20", "meal_type": "午",
                "selected_candidate_id": 21,
                "selected_candidate": {"candidate_id": 21, "dishes": [{"name": "白萝卜炖牛肉"}],
                                       "reason_codes": ["macro_range_relaxed"]},
            }],
        }
        seen = {}

        def fake_execute(_bc, _st, _name, args, _message, **kwargs):
            seen.update(args)
            return updated, "已调整午餐：白萝卜炖牛肉。"

        ctx = {"user_id": "u", "state": {}, "message": "把菜换成牛肉和萝卜",
               "history": [], "context": {}}
        with patch("local_edits.execute", side_effect=fake_execute):
            agent._tool_exec("replace_dish", {"old_dish_name": "X", "allow_approximate": True}, ctx)
        self.assertFalse(seen["allow_approximate"])

    def test_tool_exec_keeps_flag_when_user_consents(self):
        updated = {
            "meal_plan_id": 1, "status": "candidates", "plan_type": "日",
            "start_date": "2026-12-20", "end_date": "2026-12-20",
            "slots": [{
                "meal_slot_id": 10, "slot_date": "2026-12-20", "meal_type": "午",
                "selected_candidate_id": 21,
                "selected_candidate": {"candidate_id": 21, "dishes": [{"name": "白萝卜炖牛肉"}],
                                       "reason_codes": ["macro_range_relaxed"]},
            }],
        }
        seen = {}

        def fake_execute(_bc, _st, _name, args, _message, **kwargs):
            seen.update(args)
            return updated, "已按近似调整午餐：白萝卜炖牛肉。"

        ctx = {"user_id": "u", "state": {}, "message": "同意近似",
               "history": [], "context": {}}
        with patch("local_edits.execute", side_effect=fake_execute):
            agent._tool_exec("replace_dish", {"old_dish_name": "X", "allow_approximate": True}, ctx)
        self.assertTrue(seen["allow_approximate"])

    def test_tool_exec_uses_backend_reason(self):
        err = bc.BackendError(
            "菜库里没有同时含「牛肉、萝卜」的菜",
            code=2006,
            data={"reason": "no_matching_dish", "terms": ["牛肉", "萝卜"], "partial": []},
        )
        ctx = {
            "user_id": "u", "state": {}, "message": "青椒洋葱炒猪肉",
            "history": [], "context": {},
        }
        with patch("local_edits.execute", side_effect=err):
            out = agent._tool_exec("replace_dish", {"old_dish_name": "青椒洋葱炒猪肉"}, ctx)
        self.assertTrue(out["terminal"])
        self.assertIn("没找到", out["reply"])
        self.assertNotIn("忌口", out["reply"])
        self.assertIn("严禁编造忌口", out["narration"]["messages"][-1]["content"])


if __name__ == "__main__":
    unittest.main()


def _plan():
    return {
        "meal_plan_id": 1, "status": "candidates", "plan_type": "日",
        "start_date": "2026-12-20", "end_date": "2026-12-20",
        "slots": [{
            "meal_slot_id": 10, "slot_date": "2026-12-20", "meal_type": "午",
            "selected_candidate_id": 21,
            "selected_candidate": {
                "candidate_id": 21,
                "dishes": [{"name": "白萝卜炖牛肉", "dish_id": "DISH-BEEF"}],
                "reason_codes": [],
            },
        }],
    }


class PendingEditTests(unittest.TestCase):
    def test_ask_clarification_stores_pending(self):
        ctx = {"user_id": "u", "state": {}, "message": "换一道菜", "history": [], "context": {}}
        agent._tool_exec("ask_clarification", {
            "question": "你想换掉午餐里的哪一道？",
            "pending_tool": "replace_dish",
            "pending_args": {"meal_type": "午餐", "replacement_query": "牛肉和萝卜"},
        }, ctx)
        pending = ctx["state"]["_pending_edit"]
        self.assertEqual(pending["tool"], "replace_dish")
        self.assertEqual(pending["args"]["replacement_query"], "牛肉和萝卜")

    def test_ask_clarification_infers_pending(self):
        ctx = {"user_id": "u", "state": {}, "message": "换一道菜", "history": [], "context": {}}
        agent._tool_exec("ask_clarification", {"question": "你想换掉哪一道？"}, ctx)
        self.assertEqual(ctx["state"]["_pending_edit"]["tool"], "replace_dish")

    def test_run_answers_pending_with_dish(self):
        state = {
            "v21_plans": [_plan()],
            "_pending_edit": {
                "tool": "replace_dish",
                "args": {"meal_type": "午餐", "replacement_query": "牛肉和萝卜"},
                "question": "你想换掉午餐里的哪一道？",
            },
        }
        seen = {}

        def fake_execute(_bc, _st, _name, args, _message, **kwargs):
            seen.update(args)
            seen["_preserve"] = kwargs.get("preserve_target")
            return _plan(), "已调整午餐：白萝卜炖牛肉。"

        with patch("local_edits.execute", side_effect=fake_execute):
            out = agent._run("u", "白萝卜炖牛肉", [], state=state, context={})
        self.assertIn("narration", out)
        self.assertEqual(seen["old_dish_name"], "白萝卜炖牛肉")
        self.assertEqual(seen["replacement_query"], "牛肉和萝卜")
        self.assertTrue(seen["_preserve"])
        self.assertNotIn("_pending_edit", state)

    def test_llm_tool_call_merges_pending_args(self):
        state = {"_pending_edit": {
            "tool": "replace_dish",
            "args": {"replacement_query": "牛肉和萝卜"},
            "question": "换哪一道？",
        }}
        seen = {}

        def fake_execute(_bc, _st, _name, args, _message, **kwargs):
            seen.update(args)
            return _plan(), "已调整午餐：白萝卜炖牛肉。"

        ctx = {"user_id": "u", "state": state, "message": "青椒洋葱炒猪肉",
               "history": [], "context": {}}
        with patch("local_edits.execute", side_effect=fake_execute):
            agent._tool_exec("replace_dish", {"old_dish_name": "青椒洋葱炒猪肉"}, ctx)
        self.assertEqual(seen["replacement_query"], "牛肉和萝卜")
        self.assertNotIn("_pending_edit", state)

    def test_preview_tool_lists_options_and_stores_pending(self):
        ctx = {"user_id": "u", "state": {}, "message": "换掉午餐的白米饭",
               "history": [], "context": {}}
        with patch("local_edits.preview_replace", return_value=[
            {"name": "杂粮饭", "approximate": True},
            {"name": "蒸玉米", "approximate": False},
        ]):
            out = agent._tool_exec("preview_replace_dish", {"old_dish_name": "白米饭"}, ctx)
        self.assertIn("杂粮饭", out["reply"])
        self.assertIn("蒸玉米", out["reply"])
        self.assertTrue(out.get("narration") or out.get("text"))
        self.assertEqual(ctx["state"]["_pending_replace_options"]["options"], ["杂粮饭", "蒸玉米"])

    def test_pending_bare_dish_previews_options(self):
        state = {
            "v21_plans": [_plan()],
            "_pending_edit": {"tool": "replace_dish", "args": {}, "question": "换哪一道？"},
        }
        seen = {}

        def fake_preview(_bc, _st, args, _message):
            seen.update(args)
            return [{"name": "白米饭", "approximate": False}]

        with patch("local_edits.preview_replace", side_effect=fake_preview):
            out = agent._run("u", "白萝卜炖牛肉", [], state=state, context={})
        self.assertEqual(seen["old_dish_name"], "白萝卜炖牛肉")
        self.assertIn("白米饭", out["reply"])
        self.assertTrue(out.get("narration") or out.get("text"))
        self.assertIn("_pending_replace_options", state)

    def test_direct_replace_request_previews_options(self):
        state = {"v21_plans": [_plan()]}
        seen = {}

        def fake_preview(_bc, _st, args, _message):
            seen.update(args)
            return [{"name": "白米饭", "approximate": False},
                    {"name": "蒸玉米", "approximate": False}]

        with patch("local_edits.preview_replace", side_effect=fake_preview):
            out = agent._run("u", "换掉午餐的白萝卜炖牛肉", [], state=state, context={})
        self.assertEqual(seen["old_dish_name"], "白萝卜炖牛肉")
        self.assertIn("白米饭", out["reply"])
        self.assertTrue(out.get("narration") or out.get("text"))
        self.assertIn("_pending_replace_options", state)

    def test_pending_options_choice(self):
        state = {"_pending_replace_options": {
            "args": {"old_dish_name": "白米饭", "meal_type": "午餐"},
            "options": ["杂粮饭", "蒸玉米"],
        }}
        seen = {}

        def fake_execute(_bc, _st, _name, args, _message, **kwargs):
            seen.update(args)
            return _plan(), "已调整午餐。"

        with patch("local_edits.execute", side_effect=fake_execute):
            agent._run("u", "杂粮饭", [], state=state, context={})
        self.assertEqual(seen["replacement_query"], "杂粮饭")
        self.assertNotIn("_pending_replace_options", state)

    def test_generic_swap_and_target_inference(self):
        state = {"v21_plans": [_plan()]}
        self.assertTrue(agent._is_generic_dish_swap("换一道菜", state))
        self.assertFalse(agent._is_generic_dish_swap("换掉白萝卜炖牛肉", state))
        self.assertFalse(agent._is_generic_dish_swap("换菜有什么建议", state))
        self.assertIsNone(agent._infer_pending_tool("换菜有什么建议"))
        self.assertEqual(agent._infer_pending_tool("换一道菜"), "replace_dish")
        hits = agent._pending_target_from_dish(state, "白萝卜炖牛肉")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["meal_type"], "午")
        self.assertEqual(hits[0]["slot_date"], "2026-12-20")

    def test_pending_ignores_non_dish_answer(self):
        state = {
            "v21_plans": [_plan()],
            "_pending_edit": {"tool": "replace_dish", "args": {}, "question": "换哪一道？"},
        }
        with patch("local_edits.execute") as ex, \
             patch("agent.classify", return_value={"intent": "chat"}), \
             patch("agent._load_profile", return_value=None), \
             patch("agent._agent_loop", return_value={"text": "请告诉我菜名", "blocks": []}):
            agent._run("u", "好的", [], state=state, context={})
        ex.assert_not_called()
        self.assertIn("_pending_edit", state)

    def test_pending_target_matches_shortened_name(self):
        plan = _plan()
        plan["slots"][0]["selected_candidate"]["dishes"] = [
            {"name": "少油番茄炒蛋（少盐）", "dish_id": "DISH-TOMATO-EGG"}
        ]
        hits = agent._pending_target_from_dish({"v21_plans": [plan]}, "午餐的番茄炒蛋")
        self.assertEqual(len(hits), 1)

    def test_pending_no_hit_asks_for_card_name(self):
        state = {
            "v21_plans": [_plan()],
            "_pending_edit": {"tool": "replace_dish", "args": {}, "question": "换哪一道？"},
        }
        with patch("local_edits.execute") as ex:
            out = agent._run("u", "蒜香排骨", [], state=state, context={})
        ex.assert_not_called()
        self.assertIn("没在餐卡里定位到", out["text"])
        self.assertIn("白萝卜炖牛肉", out["text"])
        self.assertNotIn("知识库暂未收录", out["text"])
        self.assertIn("_pending_edit", state)

    def test_pending_target_ambiguous_across_slots(self):
        plan = _plan()
        plan["slots"].append({
            "meal_slot_id": 11, "slot_date": "2026-12-20", "meal_type": "晚",
            "selected_candidate_id": 22,
            "selected_candidate": {"candidate_id": 22,
                                   "dishes": [{"name": "白萝卜炖牛肉", "dish_id": "DISH-BEEF"}]},
        })
        hits = agent._pending_target_from_dish({"v21_plans": [plan]}, "白萝卜炖牛肉")
        self.assertEqual(len(hits), 2)

    def test_pending_answer_infers_target_from_dish(self):
        state = {
            "v21_plans": [_plan()],
            "_pending_edit": {"tool": "replace_dish", "args": {}, "question": ""},
        }
        seen = {}

        def fake_preview(_bc, _st, args, _message):
            seen.update(args)
            return [{"name": "白米饭", "approximate": False}]

        with patch("local_edits.preview_replace", side_effect=fake_preview):
            agent._run("u", "白萝卜炖牛肉", [], state=state, context={})
        self.assertEqual(seen["old_dish_name"], "白萝卜炖牛肉")
        self.assertEqual(seen["meal_type"], "午")
        self.assertEqual(seen["slot_date"], "2026-12-20")

    def test_dish_answer_detection(self):
        self.assertTrue(agent._looks_like_dish_answer("青椒洋葱炒猪肉"))
        self.assertFalse(agent._looks_like_dish_answer("第二道"))
        self.assertFalse(agent._looks_like_dish_answer("换成牛肉"))
        self.assertFalse(agent._looks_like_dish_answer("查营养素推荐量"))
        self.assertFalse(agent._looks_like_dish_answer("现在是有哪几版安排"))

    def test_plan_list_question(self):
        state = {"v21_plans": [
            {"meal_plan_id": 1, "status": "fixed", "start_date": "2026-12-04",
             "end_date": "2026-12-04", "display_index": 1, "slots": []},
            {"meal_plan_id": 2, "status": "candidates", "start_date": "2026-12-04",
             "end_date": "2026-12-04", "display_index": 2, "slots": []},
        ]}
        out = agent._run("u", "现在是有哪几版安排", [], state=state, context={})
        self.assertIn("2 版", out["text"])
        self.assertIn("已固定", out["text"])
        self.assertIn("待确认", out["text"])
