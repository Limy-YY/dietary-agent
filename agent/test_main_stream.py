import asyncio
import json
import time
import unittest
from unittest.mock import patch

import main as agent_main
import agent as agent_module


def _parse_sse(frames):
    """把 _stream 产出的 SSE 字符串解析成 [(event, data)]。"""
    events = []
    for frame in frames:
        event = data = None
        for line in frame.strip().split("\n"):
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if event is not None:
            events.append((event, data))
    return events


async def _drive(req):
    return [frame async for frame in agent_main._stream(req)]


class MainStreamTests(unittest.TestCase):
    def test_error_path_ends_with_done(self):
        """BUG-041：agent.run 抛异常时，_stream 必须仍以 done 收尾。

        直连 Agent 8001 /chat 的客户端依赖 done 结束流；若异常后只发 error
        不发 done，客户端会一直挂起。这里打桩 agent.run 抛异常，断言事件序列
        以 done(finish_reason=error) 收尾。
        """
        original_run = agent_module.run

        def boom(*args, **kwargs):
            raise RuntimeError("模拟生成失败")

        agent_module.run = boom
        try:
            req = agent_main.AgentChatRequest(user_id="u1", message="hi")
            frames = asyncio.run(_drive(req))
        finally:
            agent_module.run = original_run

        events = _parse_sse(frames)
        self.assertTrue(events, "异常路径不应产出空流")
        self.assertEqual([e for e, _ in events][-1], "done",
                         "异常后最后一帧必须是 done，否则直连客户端挂起")
        self.assertEqual(events[-1][1].get("finish_reason"), "error")

    def test_artifact_emitted_before_narration_finishes(self):
        """生成类回复：餐卡应在首个正文 token 后下发，不等整段 LLM 叙事结束。

        ui-smoke 在真实后端下曾卡在「正在生成配餐方案」：blocks 原先在叙事流
        完全结束后才下发，LLM 一慢/一挂，前端就一直看不到餐卡。
        """
        result = {
            "narration": {"messages": [{"role": "user", "content": "方案数据"}],
                          "temperature": 0.6, "fallback": ""},
            "blocks": [{"type": "meal_card", "meal_plan_id": 101}],
            "suggestions": [],
            "_suggestions_context": {
                "turn": {"kind": "plan_day", "has_profile": True, "has_plan": False},
                "prev_suggestions": [],
            },
        }

        def slow_stream(narration):
            yield "第一段"
            time.sleep(0.3)
            yield "第二段"

        with patch.object(agent_module, "run", return_value=result), \
             patch.object(agent_module, "stream_reply", side_effect=slow_stream), \
             patch.object(agent_module, "build_suggestions", return_value=[]):
            req = agent_main.AgentChatRequest(user_id="u1", message="生成一日三餐")
            events = _parse_sse(asyncio.run(_drive(req)))

        block_indexes = [
            i for i, (event, data) in enumerate(events)
            if event == "message" and (data.get("meta") or {}).get("blocks")
        ]
        deltas = [(i, data.get("delta")) for i, (event, data) in enumerate(events)
                  if event == "message" and data.get("delta")]
        self.assertEqual(len(block_indexes), 1)
        first = next(i for i, delta in deltas if delta == "第一段")
        second = next(i for i, delta in deltas if delta == "第二段")
        self.assertLess(first, block_indexes[0], "餐卡应在首个正文 token 后下发")
        self.assertLess(block_indexes[0], second, "餐卡应在整段叙事结束前下发")

    def test_narration_timeout_emits_artifact_and_done(self):
        """LLM 首 token 超时：用确定性 fallback 收尾，餐卡与 done 仍要下发。"""
        result = {
            "narration": {"messages": [{"role": "user", "content": "方案数据"}],
                          "temperature": 0.6, "fallback": "兜底正文"},
            "blocks": [{"type": "meal_card", "meal_plan_id": 102}],
            "suggestions": [],
            "_suggestions_context": {
                "turn": {"kind": "plan_day", "has_profile": True, "has_plan": False},
                "prev_suggestions": [],
            },
        }

        def blocked_stream(narration):
            time.sleep(0.5)
            yield "迟到的正文"

        with patch.object(agent_module, "run", return_value=result), \
             patch.object(agent_module, "stream_reply", side_effect=blocked_stream), \
             patch.object(agent_module, "build_suggestions", return_value=[]), \
             patch.object(agent_main.config, "NARRATION_FIRST_TOKEN_TIMEOUT_S", 0.05), \
             patch.object(agent_main.config, "NARRATION_MAX_S", 0.15):
            started = time.monotonic()
            req = agent_main.AgentChatRequest(user_id="u1", message="生成一日三餐")
            events = _parse_sse(asyncio.run(_drive(req)))
            elapsed = time.monotonic() - started

        self.assertLess(elapsed, 0.4, "超时后应立即收尾，不能等 LLM")
        self.assertTrue(
            any(event == "message" and (data.get("meta") or {}).get("blocks")
                for event, data in events),
            "超时也必须下发餐卡",
        )
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1].get("finish_reason"), "stop")
        text = "".join(data.get("delta", "") for event, data in events if event == "message")
        self.assertIn("兜底正文", text)


def _followup_result(fallback=None, blocks=None):
    return {
        "narration": {"messages": [{"role": "user", "content": "资料：红肉含铁高"}],
                      "temperature": 0.6, "fallback": ""},
        "blocks": blocks or [],
        "suggestions": fallback or ["兜底A", "兜底B"],
        "_suggestions_context": {
            "turn": {"kind": "rag_qa", "has_profile": True, "has_plan": False},
            "prev_suggestions": [],
        },
    }


def _fake_stream(narration):
    yield "回答"


class FollowupStreamTests(unittest.TestCase):
    def test_done_carries_llm_suggestions(self):
        with patch.object(agent_module, "run", return_value=_followup_result()), \
             patch.object(agent_module, "stream_reply", side_effect=_fake_stream), \
             patch.object(agent_module, "build_suggestions",
                          return_value=["经期缺铁怎么补", "维C和铁怎么搭配", "按我的情况排三餐"]) as build:
            req = agent_main.AgentChatRequest(user_id="u1", message="缺铁吃什么")
            events = _parse_sse(asyncio.run(_drive(req)))

        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["suggestions"],
                         ["经期缺铁怎么补", "维C和铁怎么搭配", "按我的情况排三餐"])
        build.assert_called_once()

    def test_followup_timeout_falls_back(self):
        def slow_build(*args, **kwargs):
            time.sleep(0.5)
            return ["慢结果1", "慢结果2"]

        started = time.monotonic()
        with patch.object(agent_module, "run", return_value=_followup_result()), \
             patch.object(agent_module, "stream_reply", side_effect=_fake_stream), \
             patch.object(agent_module, "build_suggestions", side_effect=slow_build), \
             patch.object(agent_main.config, "FOLLOWUP_TIMEOUT_S", 0.05):
            req = agent_main.AgentChatRequest(user_id="u1", message="缺铁吃什么")
            events = _parse_sse(asyncio.run(_drive(req)))
        elapsed = time.monotonic() - started

        self.assertEqual(events[-1][1]["suggestions"], ["兜底A", "兜底B"])
        self.assertLess(elapsed, 0.3)

    def test_followup_error_falls_back(self):
        with patch.object(agent_module, "run", return_value=_followup_result()), \
             patch.object(agent_module, "stream_reply", side_effect=_fake_stream), \
             patch.object(agent_module, "build_suggestions", side_effect=RuntimeError("boom")), \
             patch.object(agent_main.logger, "warning"):
            req = agent_main.AgentChatRequest(user_id="u1", message="缺铁吃什么")
            events = _parse_sse(asyncio.run(_drive(req)))

        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["suggestions"], ["兜底A", "兜底B"])

    def test_real_build_path_produces_filtered_suggestions(self):
        with patch.object(agent_module, "run", return_value=_followup_result()), \
             patch.object(agent_module, "stream_reply", side_effect=_fake_stream), \
             patch.object(agent_module, "_llm", return_value=object()), \
             patch.object(agent_module, "_llm_json",
                          return_value={"suggestions": ["经期缺铁怎么补", "维C和铁怎么搭配"]}):
            req = agent_main.AgentChatRequest(user_id="u1", message="缺铁吃什么")
            events = _parse_sse(asyncio.run(_drive(req)))

        self.assertEqual(events[-1][1]["suggestions"], ["经期缺铁怎么补", "维C和铁怎么搭配"])

    def test_cancelled_task_falls_back(self):
        async def drive():
            async def cancelled():
                raise asyncio.CancelledError()
            task = asyncio.ensure_future(cancelled())
            await asyncio.sleep(0)
            return await agent_main._resolve_suggestions(
                task, {"suggestions": ["兜底A", "兜底B"]})

        self.assertEqual(asyncio.run(drive()), ["兜底A", "兜底B"])

    def test_refines_sources_after_body_stream(self):
        """正文前发 query 兜底 sources，正文后补一帧 per-citation quotes。"""
        reference = {
            "id": 1,
            "title": "营养参考值：铁（女）",
            "source": "中国营养学会",
            "source_id": "DRIs 2023",
            "url": None,
            "snippet": "RNI 18 mg/天；UL 42 mg/天",
            "kind": "reference",
            "fallback_quote": {
                "quote": "女性（18-29岁）每天 18 mg",
                "locator": "营养参考值",
                "match": "reference",
            },
            "quotes": [],
            "reference": {
                "headline": "女性（18-29岁）每天 18 mg",
                "age_group": "18-29",
                "reference_type": "RNI",
                "value": 18,
                "ul": 42,
                "unit": "mg",
            },
        }
        result = {
            "narration": {"messages": [], "temperature": 0.6, "fallback": ""},
            "sources": [reference],
            "_citation_docs": {
                "1": {
                    "content": "RNI 18 mg/天；UL 42 mg/天",
                    "segments": [],
                    "query_best": None,
                }
            },
            "blocks": [],
            "suggestions": [],
            "_suggestions_context": {
                "turn": {"kind": "rag_qa", "has_profile": True, "has_plan": False},
                "prev_suggestions": [],
            },
        }
        with patch.object(agent_module, "run", return_value=result), \
             patch.object(agent_module, "stream_reply",
                          side_effect=lambda narration: iter(["成年女性每天需要 18 mg 铁[1]。"])), \
             patch.object(agent_module, "build_suggestions", return_value=[]):
            req = agent_main.AgentChatRequest(user_id="u1", message="铁每天需要多少")
            events = _parse_sse(asyncio.run(_drive(req)))

        source_frames = [d for e, d in events if e == "message" and "sources" in d]
        self.assertEqual(len(source_frames), 2)
        self.assertEqual(source_frames[0]["sources"][0]["quotes"], [])
        self.assertEqual(source_frames[1]["sources"][0]["quotes"][0]["match"], "reference")
        done = [d for e, d in events if e == "done"][-1]
        self.assertEqual(
            done["sources"][0]["quotes"][0]["quote"], "女性（18-29岁）每天 18 mg"
        )
        self.assertNotIn("_citation_docs", json.dumps(events, ensure_ascii=False))

    def test_quick_actions_skips_followup(self):
        result = {
            "text": "请选择处理方式",
            "blocks": [{"type": "quick_actions"}],
            "suggestions": ["兜底A", "兜底B"],
            "_suggestions_context": {
                "turn": {"kind": "report", "has_profile": True, "has_plan": True},
                "prev_suggestions": [],
            },
        }
        with patch.object(agent_module, "run", return_value=result), \
             patch.object(agent_module, "build_suggestions") as build:
            req = agent_main.AgentChatRequest(user_id="u1", message="确认方案")
            events = _parse_sse(asyncio.run(_drive(req)))

        build.assert_not_called()
        self.assertEqual(events[-1][1]["suggestions"], ["兜底A", "兜底B"])


if __name__ == "__main__":
    unittest.main()
