# -*- coding: utf-8 -*-
"""档案多轮合并回归：不重复追问、过敏/疾病不丢、建档后重放原始配餐请求。"""
import unittest
from unittest.mock import patch

import agent


FULL_PLAN_REQUEST = (
    "我28岁，身高175cm，体重80kg，平时久坐办公，想减脂。"
    "我有高血压、高血脂和痛风史，海鲜和大豆过敏。"
    "请帮我安排今天的三餐减脂家常菜，少油少盐。"
)


class ProfilePatchUnitTests(unittest.TestCase):
    def test_regex_extracts_full_request(self):
        patch = agent._regex_profile_patch(FULL_PLAN_REQUEST)
        self.assertEqual(patch["age"], 28)
        self.assertEqual(patch["height_cm"], 175.0)
        self.assertEqual(patch["weight_kg"], 80.0)
        self.assertEqual(patch["goal_code"], "fat_loss")
        self.assertEqual(patch["activity_level"], "久坐少动")
        self.assertEqual(patch["allergies"], ["海鲜", "大豆"])
        self.assertEqual(set(patch["conditions"]), {"hypertension", "hyperlipidemia", "gout"})

    def test_regex_extracts_form_reply(self):
        patch = agent._regex_profile_patch("男，28，175，80，减脂。")
        self.assertEqual(patch["gender"], "男")
        self.assertEqual(patch["age"], 28)
        self.assertEqual(patch["height_cm"], 175.0)
        self.assertEqual(patch["weight_kg"], 80.0)
        self.assertEqual(patch["goal_code"], "fat_loss")

    def test_question_is_not_treated_as_diagnosis(self):
        self.assertEqual(agent._regex_profile_patch("高血压能吃咸菜吗"), {})

    def test_normalize_maps_chinese_conditions_and_drops_unknown(self):
        patch = agent._normalize_profile_patch({
            "goal_code": "减脂",
            "conditions": {"高血压": "confirmed", "通风": "confirmed"},
        })
        self.assertEqual(patch["goal_code"], "fat_loss")
        self.assertEqual(patch["conditions"], {"hypertension": {"status": "confirmed"}})

    def test_merge_keeps_existing_allergies_and_conditions(self):
        existing = {
            "gender": "男", "age": 28, "height_cm": 175, "weight_kg": 80,
            "goal_code": "fat_loss", "allergies": ["海鲜"],
            "conditions": {"gout": {"status": "confirmed"}},
        }
        merged = agent._merge_profile_patch(existing, {"weight_kg": 82, "allergies": ["大豆"]})
        self.assertEqual(merged["weight_kg"], 82)
        self.assertEqual(merged["allergies"], ["海鲜", "大豆"])
        self.assertEqual(merged["conditions"], {"gout": {"status": "confirmed"}})

    def test_clarify_text_only_asks_for_missing(self):
        draft = agent._regex_profile_patch(FULL_PLAN_REQUEST)
        text = agent._profile_clarify_text(draft, agent._profile_missing_fields(draft))
        self.assertIn("还差：性别", text)
        self.assertNotIn("年龄", text.split("还差：")[1])
        self.assertIn("已记下", text)

    def test_repeat_clarify_does_not_relay_full_draft(self):
        draft = agent._regex_profile_patch(FULL_PLAN_REQUEST)
        text = agent._profile_clarify_text(draft, ["gender"], repeat=True)
        self.assertIn("还差：性别", text)
        self.assertNotIn("已记下", text)
        self.assertNotIn("175cm", text)

    def test_clarify_reply_answers_question_and_appends_missing_suffix(self):
        st = {"_last_turn": {}}
        draft = agent._regex_profile_patch(FULL_PLAN_REQUEST)
        with patch.object(agent, "_llm", return_value=object()), \
             patch.object(agent.bc, "rag_query", return_value={}), \
             patch.object(agent, "_llm_reply",
                          return_value={"messages": [], "fallback": "x"}) as llm_reply:
            out = agent._profile_clarify_reply(
                st, draft, ["gender"], FULL_PLAN_REQUEST, []
            )
        self.assertIn("性别", out["suffix"])
        self.assertEqual(out["narration"]["first_token_timeout_s"], 20.0)
        self.assertEqual(st["_last_turn"]["profile_missing"], ["gender"])
        # 模型拿到的是用户原问题，而不是只让它追问档案。
        self.assertIn("少油少盐", llm_reply.call_args[0][1])

    def test_plan_clarify_does_not_offer_build_chip(self):
        out = agent._suggestions(
            {"text": "还差：性别"},
            {"kind": "plan_day", "has_profile": False, "profile_missing": ["gender"]},
        )
        self.assertEqual(out, [])


class ProfileMergeFlowTests(unittest.TestCase):
    """走 _run 的多轮链路：第 1 轮只缺性别，第 2 轮建档，第 3 轮补性别并重放配餐。"""

    def setUp(self):
        self.state = {}
        self.upserts = []

    def _fake_upsert(self, user_id, **fields):
        self.upserts.append({"user_id": user_id, **fields})
        return {}

    def _fake_load_profile(self, user_id):
        if not self.upserts:
            return None
        fields = dict(self.upserts[-1])
        fields.pop("user_id", None)
        fields.pop("extras", None)
        return fields

    def test_multiturn_profile_then_replay_original_plan(self):
        with patch.object(agent, "_extract_profile_patch", return_value={}), \
             patch.object(agent, "_llm", return_value=None), \
             patch.object(agent, "_load_profile", side_effect=self._fake_load_profile), \
             patch.object(agent.bc, "upsert_profile", side_effect=self._fake_upsert), \
             patch.object(agent, "_run_plan", return_value={"text": "plan-ok", "blocks": []}) as run_plan:
            # 第 1 轮：完整配餐请求，只缺性别。
            with patch.object(agent, "classify", return_value={"intent": "plan_day"}):
                first = agent._run("u1", FULL_PLAN_REQUEST, [], state=self.state)
            self.assertIn("还差：性别", first["text"])
            self.assertNotIn("年龄", first["text"].split("还差：")[1])
            self.assertEqual(self.state["_pending_plan"]["message"], FULL_PLAN_REQUEST)
            self.assertEqual(self.upserts, [])

            # 第 2 轮：用户说「现在建档」，仍只问性别，不再把 5 项重问一遍。
            with patch.object(agent, "classify", return_value={"intent": "profile_build"}):
                second = agent._run("u1", "现在建档", [], state=self.state)
            self.assertIn("还差：性别", second["text"])
            self.assertNotIn("身高", second["text"].split("还差：")[1])
            self.assertEqual(self.upserts, [])

            # 第 3 轮：只补「男」，建档成功并原样重放第 1 轮的配餐请求。
            with patch.object(agent, "classify", return_value={"intent": "profile_build"}):
                third = agent._run("u1", "男", [], state=self.state)
            self.assertEqual(third["text"], "plan-ok")
            self.assertEqual(len(self.upserts), 1)
            saved = self.upserts[0]
            self.assertEqual(saved["gender"], "男")
            self.assertEqual(saved["age"], 28)
            self.assertEqual(saved["height_cm"], 175.0)
            self.assertEqual(saved["weight_kg"], 80.0)
            self.assertEqual(saved["goal_code"], "fat_loss")
            self.assertEqual(saved["allergies"], ["海鲜", "大豆"])
            self.assertEqual(set(saved["conditions"]), {"hypertension", "hyperlipidemia", "gout"})
            self.assertEqual(run_plan.call_args[0][2], FULL_PLAN_REQUEST)
            self.assertEqual(run_plan.call_args[0][3], "plan_day")

    def test_single_turn_complete_profile_runs_plan_immediately(self):
        message = "男，" + FULL_PLAN_REQUEST
        with patch.object(agent, "_extract_profile_patch", return_value={}), \
             patch.object(agent, "_load_profile", side_effect=self._fake_load_profile), \
             patch.object(agent.bc, "upsert_profile", side_effect=self._fake_upsert), \
             patch.object(agent, "_run_plan", return_value={"text": "plan-ok", "blocks": []}) as run_plan:
            with patch.object(agent, "classify", return_value={"intent": "plan_day"}):
                result = agent._run("u1", message, [], state=self.state)
        self.assertEqual(result["text"], "plan-ok")
        self.assertEqual(len(self.upserts), 1)
        self.assertEqual(self.upserts[0]["allergies"], ["海鲜", "大豆"])
        self.assertEqual(run_plan.call_args[0][2], message)

    def test_existing_profile_partial_update_keeps_allergies_and_conditions(self):
        existing = {
            "gender": "男", "age": 28, "height_cm": 175, "weight_kg": 80,
            "goal_code": "fat_loss", "activity_level": "久坐少动",
            "allergies": ["海鲜", "大豆"],
            "conditions": {"gout": {"status": "confirmed"}},
        }
        with patch.object(agent, "_extract_profile_patch", return_value={}), \
             patch.object(agent, "_load_profile", return_value=existing), \
             patch.object(agent.bc, "upsert_profile", side_effect=self._fake_upsert), \
             patch.object(agent, "_agent_loop", return_value={"text": "ok", "blocks": []}):
            with patch.object(agent, "classify", return_value={"intent": "chat"}):
                agent._run("u1", "我体重改成82公斤", [], state=self.state)
        self.assertEqual(len(self.upserts), 1)
        saved = self.upserts[0]
        self.assertEqual(saved["weight_kg"], 82.0)
        self.assertEqual(saved["allergies"], ["海鲜", "大豆"])
        self.assertEqual(saved["conditions"], {"gout": {"status": "confirmed"}})


if __name__ == "__main__":
    unittest.main()
