"""IMP-087：无档案时只有配餐类请求需要 clarify，问答/闲聊放行。"""
import unittest

from app.routers.chat import _looks_like_plan_request


class PlanIntentGate(unittest.TestCase):
    def test_plan_requests_need_profile(self):
        cases = [
            "生成一日三餐",
            "帮我安排今天的三餐",
            "推荐一餐搭配",
            "排一周食谱",
            "今天吃什么",
            "调整午餐",
            "给我配个餐",
            "重新生成本周方案",
        ]
        for msg in cases:
            with self.subTest(msg=msg):
                self.assertTrue(_looks_like_plan_request(msg))

    def test_questions_and_chat_bypass_profile(self):
        cases = [
            "缺铁吃什么",
            "蛋白质是什么",
            "为什么会发胖",
            "你好",
            "维生素C有什么作用",
            "减脂期要注意什么",
            "怎么补钙",
            "换一换",
        ]
        for msg in cases:
            with self.subTest(msg=msg):
                self.assertFalse(_looks_like_plan_request(msg))


if __name__ == "__main__":
    unittest.main()
