import unittest
from unittest.mock import patch

import agent


class PendingPlanAfterProfile(unittest.TestCase):
    """建档成功后，接着被 clarify 打断的那条配餐请求执行。"""

    def test_returns_plan_request_not_yet_answered(self):
        history = [
            {"role": "user", "content": "帮我生成一日三餐"},
            {"role": "assistant", "content": ""},  # clarify 落库的是空消息
        ]
        with patch.object(agent, "classify", return_value={"intent": "plan_day"}):
            got = agent._pending_plan_request(history)
        self.assertIsNotNone(got)
        self.assertEqual(got[0], "帮我生成一日三餐")
        self.assertEqual(got[1]["intent"], "plan_day")

    def test_skips_when_already_answered(self):
        history = [
            {"role": "user", "content": "帮我生成一日三餐"},
            {"role": "assistant", "content": "已经为你生成三餐方案。"},
        ]
        with patch.object(agent, "classify", return_value={"intent": "plan_day"}):
            self.assertIsNone(agent._pending_plan_request(history))

    def test_ignores_non_plan_previous_message(self):
        history = [{"role": "user", "content": "你好"}]
        with patch.object(agent, "classify", return_value={"intent": "chat"}):
            self.assertIsNone(agent._pending_plan_request(history))

    def test_empty_history(self):
        self.assertIsNone(agent._pending_plan_request([]))
        self.assertIsNone(agent._pending_plan_request(None))


if __name__ == "__main__":
    unittest.main()
