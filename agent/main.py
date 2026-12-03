# -*- coding: utf-8 -*-
"""Agent 独立服务：FastAPI + SSE 对话。

启动：
    .\\.venv\\Scripts\\python -m uvicorn main:app --host 127.0.0.1 --port 8001

前端契约见 ../frontend/docs/agent-output-contract.md。
后端 /agent/chat 代理本服务的方式见 ../backend 的 chat.py 联调补丁（README 有说明）。
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from functools import partial

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

import agent
import backend_client
import citations
import config
import html_guard

logger = logging.getLogger(__name__)
app = FastAPI(title="膳食搭配智能体 - Agent 服务", version="0.1.0")
logger = logging.getLogger(__name__)


class AgentChatRequest(BaseModel):
    user_id: str = "demo-user"
    message: str
    conversation_id: str | int | None = None
    # 后端 /agent/chat 代调时透传调用方 JWT，Agent 再拿它去调后端 REST（否则一律 401）
    token: str | None = None
    # 最近若干轮 user/assistant 历史（后端已落库，代调时透传），供 LLM 多轮上下文
    history: list[dict] | None = None
    # Backend 已校验归属的卡片目标；仅作为真实 ID 定位提示。
    context: dict | None = None
    # 静默按钮动作（换一换/选用/确认）：跳过 LLM 叙事，直接下发结构化 block + done。
    # 前端 silentAction 只消费 meal_card、正文被丢弃，叙事纯属浪费 DeepSeek 数秒延迟。
    silent: bool = False


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _start_suggestions(req: AgentChatRequest, result: dict):
    """在正文流式前启动 LLM 追问任务；跳过时返回 None，由规则表兜底。"""
    ctx = result.get("_suggestions_context") or {}
    if agent.followup_skipped(result, silent=req.silent,
                              user_message=req.message, turn=ctx.get("turn")):
        return None
    return asyncio.create_task(run_in_threadpool(partial(
        agent.build_suggestions,
        req.message,
        result,
        ctx.get("turn"),
        req.history,
        ctx.get("prev_suggestions") or [],
    )))


async def _resolve_suggestions(task, result: dict) -> list:
    """LLM 追问优先；正文结束后最多再等 FOLLOWUP_TIMEOUT_S。

    等待预算从「正文流结束」开始算，而不是任务启动时：追问通常与正文并行、
    在流式期间就已跑完；短回答时给它一次补交卷的机会，避免白白回落规则表。
    """
    fallback = result.get("suggestions") or []

    def _accept(values):
        return (values[:config.FOLLOWUP_MAX_ITEMS]
                if isinstance(values, list) and len(values) >= 2 else fallback)

    if task is None:
        return fallback
    if task.done():
        try:
            return _accept(task.result())
        except asyncio.CancelledError:
            return fallback
        except Exception:
            return fallback
    done, _ = await asyncio.wait({task}, timeout=config.FOLLOWUP_TIMEOUT_S)
    if task not in done:
        task.cancel()
        return fallback
    try:
        return _accept(task.result())
    except asyncio.CancelledError:
        return fallback
    except Exception:
        logger.warning("followup suggestions failed", exc_info=True)
        return fallback


async def _stream(req: AgentChatRequest):
    conv_id = str(req.conversation_id or f"conv_{int(time.time() * 1000)}")
    loop = asyncio.get_running_loop()
    status_q: asyncio.Queue[str] = asyncio.Queue()

    def on_status(stage: str) -> None:
        loop.call_soon_threadsafe(status_q.put_nowait, stage)

    yield _sse("message", {"conversation_id": conv_id, "delta": ""})

    # agent.run 是同步阻塞（内部走 requests 调后端 REST）。放到线程池执行，
    # 当前 ASGI task 的 ContextVar（token）会被复制到线程，agent 内的 REST 调用
    # 因此带上本请求的身份；并发请求各自独立 task，不串号。
    agent_task = asyncio.create_task(
        run_in_threadpool(partial(agent.run, req.user_id, req.message, req.history,
                                  on_status, conversation_id=conv_id, context=req.context or {}))
    )

    if req.silent:
        # 静默按钮动作（换一换/选用/确认）：前端只消费 meal_card/done、丢弃 status，
        # 直接等 agent.run 结果，省去 50ms 轮询带来的平均 ~25ms 白等。
        try:
            result = await agent_task
        except Exception as e:
            yield _sse("error", {"code": 2003, "message": f"生成失败：{e}"})
            yield _sse("done", {"conversation_id": conv_id, "finish_reason": "error"})
            return
    else:
        # 实时转发「过程状态」（thinking 步骤），直到 agent.run 结束
        while not agent_task.done():
            try:
                stage = status_q.get_nowait()
            except asyncio.QueueEmpty:
                await asyncio.sleep(0.05)
                continue
            yield _sse("status", {"stage": stage})
        # 让事件循环先处理 run() 结束前最后一刻 call_soon_threadsafe 排队的 status，再排空
        await asyncio.sleep(0)
        while not status_q.empty():
            stage = status_q.get_nowait()
            yield _sse("status", {"stage": stage})

        try:
            result = agent_task.result()
        except Exception as e:  # 生成中失败 → error 事件，前端可重试
            yield _sse("error", {"code": 2003, "message": f"生成失败：{e}"})
            yield _sse("done", {"conversation_id": conv_id, "finish_reason": "error"})
            return

    # Silent card actions must return an updated card for the requested plan.
    # Text-only errors (including fixed-plan conflicts) must not become successful done events.
    action = (req.context or {}).get("action")
    if req.silent and action in ("swap_candidate", "choose_candidate", "confirm"):
        ctx = req.context or {}
        cards = [b for b in result.get("blocks", []) if b.get("type") == "meal_card"
                 and str(b.get("meal_plan_id")) == str(ctx.get("meal_plan_id"))]
        matched = False
        for card in cards:
            if action == "confirm":
                matched = matched or card.get("status") == "fixed"
            else:
                for slot in card.get("slots", []):
                    if str(slot.get("meal_slot_id")) != str(ctx.get("meal_slot_id")):
                        continue
                    if action == "choose_candidate":
                        matched = matched or str(slot.get("selected_candidate_id")) == str(ctx.get("candidate_id"))
                    else:
                        matched = matched or bool(slot.get("selected_candidate_id"))
        if not matched:
            # 固定方案冲突：confirm 遇到同期 fixed 方案时，Agent 返回的是 quick_actions（替换/取消）
            # 而非 meal_card。这里不能当普通错误吞掉，保留 2005 让前端退回对话路径渲染按钮。
            conflict = action == "confirm" and any(
                b.get("type") == "quick_actions" for b in (result.get("blocks") or [])
            )
            code = 2005 if conflict else 2003
            yield _sse("error", {"code": code, "message": result.get("text") or "未获操作成功确认，请刷新方案核对。"})
            yield _sse("done", {"conversation_id": conv_id, "finish_reason": "error"})
            return

    # B1：LLM 追问与正文流式并行。任务在下面的 yield 让出事件循环时开始执行，
    # 不阻塞首字；收尾时最多等 FOLLOWUP_TIMEOUT_S，超时/失败回退规则表。
    suggestion_task = _start_suggestions(req, result)
    try:
        # A10：sources 先于正文下发。agent.run() 此时已完成检索，sources 已在 result 里；
        # 前端据此在流式期间就能把 [n] 渲染成上标气泡，不必等 done（避免先露 [1] 再跳变）。
        sources = result.get("sources") or []
        # 内部全文只用于正文结束后的 claim 匹配，绝不随 sources 下发。
        citation_docs = result.pop("_citation_docs", None)
        if sources and not req.silent:
            yield _sse("message", {"sources": sources})

        # 正文先行：narration 走真 token 流（LLM stream=True），否则整段下发固定文本。
        # 结构化 block 不再等整段叙事结束：首个正文 token 到达即下发餐卡/报告，剩余正文继续流式。
        # 否则 LLM 长尾（或挂起）会让确定性产物迟迟不出现，真实后端下表现为「一直停在正在生成」。
        # silent：静默按钮动作直接跳过叙事（前端已丢弃正文），落卡 + done 即可。
        text_parts: list[str] = []
        narration = result.get("narration")
        blocks = result.get("blocks") or []
        blocks_emitted = False

        def _blocks_frame() -> str | None:
            nonlocal blocks_emitted
            if not blocks or blocks_emitted:
                return None
            blocks_emitted = True
            return _sse("message", {"meta": {"blocks": blocks}, "conversation_id": conv_id})

        if narration is not None and not req.silent:
            # 工具已跑完，进入「组织回复」阶段：覆盖最后一条工具状态，填补 LLM 首 token 前的空档
            yield _sse("status", {"stage": "正在整理回复"})
            token_q: asyncio.Queue[str | None] = asyncio.Queue()
            abandoned = threading.Event()

            def _run_stream() -> None:
                try:
                    # P2：流式剥离模型可能输出的 HTML 标签，前端与落库都拿到干净正文
                    for tok in html_guard.strip_html_stream(agent.stream_reply(narration)):
                        if abandoned.is_set():
                            break
                        loop.call_soon_threadsafe(token_q.put_nowait, tok)
                finally:
                    if not abandoned.is_set():
                        try:
                            loop.call_soon_threadsafe(token_q.put_nowait, None)
                        except RuntimeError:
                            pass

            threading.Thread(target=_run_stream, daemon=True).start()
            started = time.monotonic()
            first_token = True
            while True:
                budget = config.NARRATION_MAX_S - (time.monotonic() - started)
                if budget <= 0:
                    abandoned.set()
                    break
                wait = min(budget, config.NARRATION_FIRST_TOKEN_TIMEOUT_S) if first_token else budget
                try:
                    tok = await asyncio.wait_for(token_q.get(), timeout=wait)
                except asyncio.TimeoutError:
                    abandoned.set()
                    break
                if tok is None:
                    break
                text_parts.append(tok)
                yield _sse("message", {"delta": tok})
                if first_token:
                    # 先让正文第一个 token 到达（正文气泡在 DOM 中位于餐卡上方），
                    # 再下发 blocks，避免卡片先出现后被气泡顶下去；仍不等整段叙事结束。
                    first_token = False
                    frame = _blocks_frame()
                    if frame:
                        yield frame

            if not text_parts and narration.get("fallback"):
                # LLM 首 token 超时 / 空流：用确定性 fallback 兜底，保证正文非空
                fallback = narration["fallback"]
                text_parts.append(fallback)
                yield _sse("message", {"delta": fallback})

            suffix = html_guard.strip_html_tags(result.get("suffix") or "")
            if suffix:
                text_parts.append(suffix)
                yield _sse("message", {"delta": suffix})
        elif narration is None and not req.silent:
            text = html_guard.strip_html_tags(result.get("text") or "")
            if text:
                text_parts.append(text)
                yield _sse("message", {"delta": text})

        # A10：正文流结束后，按每处 [n] 的 claim 选出对应原文摘录，补发一帧 sources。
        # 流式期间前端先用 fallback_quote；这里把精确 quotes 覆盖上去。
        full_text = "".join(text_parts)
        if sources and citation_docs and full_text.strip() and not req.silent:
            try:
                refined = citations.refine_sources(
                    sources, citation_docs, full_text, req.message
                )
                if refined:
                    sources = refined
                    yield _sse("message", {"sources": sources})
            except Exception:  # noqa: BLE001
                logger.exception("引用摘录匹配失败，保留 fallback sources")

        # 结构化 block：叙事路径已在首个 token 后下发；无叙事/静默/首 token 超时在此补发
        frame = _blocks_frame()
        if frame:
            yield frame

        suggestions = await _resolve_suggestions(suggestion_task, result)
        agent.remember_suggestions(req.user_id, conv_id, suggestions)
        yield _sse("done", {
            "conversation_id": conv_id,
            "message_id": f"msg_{int(time.time() * 1000)}",
            "finish_reason": "stop",
            # B1：快捷追问随 done 下发，后端透传、前端渲染成气泡下方 chip
            "suggestions": suggestions,
            # A10 结构化引用 / A12 结构化分节：done 里保留一份兜底（提前 sources 已随 message 下发）
            "sources": sources,
            "sections": result.get("sections") or [],
            # P1：医疗免责声明由代码统一附加，前端渲染成独立脚注；模型正文不再自己写
            "disclaimer": result.get("disclaimer") or "",
        })
    finally:
        if suggestion_task is not None and not suggestion_task.done():
            suggestion_task.cancel()


@app.post("/chat")
async def chat(req: AgentChatRequest) -> StreamingResponse:
    """与智能体对话（SSE）。"""
    # 后端透传的 JWT 交给 backend_client，后续 REST 调用自动带 Authorization。
    # set_token 必须在 async 路由内（当前 task context）调用：ContextVar 会随该 task
    # 传播到 run_in_threadpool 的线程；若放在同步生成器里会丢失 context 而串号。
    backend_client.set_token(req.token)
    return StreamingResponse(
        _stream(req),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/health")
def health():
    return {"code": 0, "message": "success", "data": {"status": "ok", "llm": agent.llm_available()}}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.AGENT_HOST, port=config.AGENT_PORT)
