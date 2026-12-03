"""Agent 对话接口（API-14 / POST /agent/chat，SSE 流式）。

链路：前端 ←SSE← 本接口 ←SSE← Agent 服务（`agent/main.py`，`AGENT_BASE_URL` 默认 8001）

事件归一（Agent 输出 → 契约 v1.2 §2.7 五事件）
- Agent `message` {delta}          → `message` {type:"text", content: delta}
- Agent `message` {meta:{blocks}}  → `artifact`（仅四类 type，payload 原样下发）
- Agent `done`                     → `done`（补本接口维护的 conversation_id / meal_plan_id）
- Agent `error`                    → `error`

契约 §2.7 只列 message / artifact / clarify / error / done 五类，**不发 `session`**：
conversation_id 由 `done` 下发（前端 chat.js 即从此取）。

Agent 侧仍按 v1 草案输出 nutrition / recipe_detail / sources / medical_hint / anchor / meal_plan
等 block，v1.2 前端已删除这些 type，收到后丢弃并记 warning —— 由 Agent 岗按
`frontend/docs/agent-output-contract.md` 改造 blocks.py；本接口只做事件与 type 的归一，
不伪造字段（meal_slot_id / candidate_id / macro_estimate 等需要真实落库后才成立）。

降级（保证前端不白屏）
- Agent 不可达 / 超时 → 文本兜底 + done(stop)，日志 warning
- Agent 返回非 200 或流中 error → error(2002) + done(error)
- 档案缺失 + 配餐类请求 → 本地先发 clarify，不把空档案丢给 Agent；
  知识问答 / 闲聊 / 症状咨询不要求档案，先让用户感受到价值
"""
import json
import logging
import re

import httpx
from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import BizCode, BizError
from app.core.security import decode_token
from app.db import get_db
from app.routers.mealplan import _get_plan, _serialize_plan
from app.schemas.chat import ChatRequest

router = APIRouter(prefix="/agent", tags=["agent"])
logger = logging.getLogger(__name__)

# Agent 不可达时的兜底回复（开发期 Agent 未启动不至于前端白屏）
_PLACEHOLDER_REPLY = (
    "后端通道已连通（会话已创建，消息已记录），但 Agent 服务当前不可达。"
    "请确认 agent/ 服务已在 8001 启动（AGENT_BASE_URL 可配）。"
)

# 建档所需的轻量字段（与契约 §3.3 必填项一致，v1.2 用 gender），clarify 时原样下发
_REQUIRED_PROFILE_FIELDS = ["gender", "age", "height_cm", "weight_kg", "goal_code"]

# 用户直接在对话里报身体指标时，要放行给 Agent 走建档（PUT /api/profile）。
# 不放行的话「档案缺失 → 一律 clarify」会把建档入口堵死，无档案用户永远建档不了。
_PROFILE_HINT_RE = re.compile(
    r"(男|女)|\d{2,3}\s*(?:cm|厘米|CM|公分)|\d{2,3}\s*(?:kg|KG|公斤|斤)|"
    r"(增肌|减脂|减肥|控糖|血糖|维持|养胃|调理|过敏|忌口)",
    re.IGNORECASE,
)


def _looks_like_profile_input(message: str) -> bool:
    """消息里是否带了可用于建档的身体指标/目标（命中 2 项即视为建档意图）。"""
    return len(_PROFILE_HINT_RE.findall(message or "")) >= 2


# 需要档案才能完成的「配餐类」请求。只有命中这些，才在无档案时 clarify；
# 知识问答 / 闲聊 / 症状咨询一律放行（游客也能先体验，不被建档墙拦住）。
_PLAN_INTENT_RE = re.compile(
    r"一日三餐|一周(?:的)?(?:食谱|方案|菜单|餐单)|三餐|早中晚|配餐|配个餐|配一份|"
    r"今天(?:吃|该吃|想吃什么)|"
    r"(?:生成|安排|排|配|做|来|推荐|规划|制定|换|调整|改|重做|重排)"
    r".{0,12}(?:餐|食谱|菜单|餐单|方案)",
    re.IGNORECASE,
)


def _looks_like_plan_request(message: str) -> bool:
    """是否是需要个性化档案的配餐请求（而非知识问答/闲聊）。"""
    msg = (message or "").strip()
    return bool(_PLAN_INTENT_RE.search(msg)) or _is_new_plan_request(msg)


# Agent block type → 契约 artifact type；未列出的 v1 草案 block 一律丢弃
_ARTIFACT_TYPE_MAP = {
    "meal_card": "meal_card",
    "shopping_list": "shopping_list",
    "report": "nutrition_report",
    "current_plan": "current_plan",
    "quick_actions": "quick_actions",
}

# 需要随消息落库、供历史会话回看还原的「内容型」artifact 类型。
# current_plan 是瞬时态（面板实时拉 /meal-plan/current），quick_actions 是一次性动作按钮，
# 两者回放无意义，不持久化。
_PERSISTED_ARTIFACT_TYPES = {"meal_card", "shopping_list", "nutrition_report"}

# 镜像 agent/regenerate_flow.is_new_plan_request：新一轮配餐请求不应沿用旧方案上下文。
# 后端无权 import Agent 包，这里保留同一套判定，避免 rehydrate 把旧方案带进新一轮生成。
_NEW_PLAN_NUM = r"[0-9]+|[一二两三四五六七八九十①②③④⑤⑥⑦⑧⑨⑩]"
_NEW_PLAN_PLAN_RE = re.compile(
    rf"第\s*({_NEW_PLAN_NUM})\s*(?:份|个|套)(?:方案)?|方案\s*(?:第\s*)?({_NEW_PLAN_NUM})(?:号)?"
)
_NEW_PLAN_DAY_RE = re.compile(rf"第\s*({_NEW_PLAN_NUM})\s*天")


def _is_new_plan_request(message: str) -> bool:
    """是否为一轮全新的配餐请求（镜像 agent/regenerate_flow.is_new_plan_request）。"""
    msg = (message or "").strip()
    asks = bool(re.search(r"安排|生成|推荐|规划|制定|配(?:一|个|份|套)", msg))
    scope = bool(re.search(r"方案|三餐|食谱|菜单|早餐|午餐|晚餐|早晚餐|一周|七天|\d+天|\d{1,2}[月./]\d{1,2}", msg))
    existing = bool(
        _NEW_PLAN_PLAN_RE.search(msg)
        or _NEW_PLAN_DAY_RE.search(msg)
        or re.search(r"其他.+不变|只(?:改|换|重排)|替换|换掉", msg)
    )
    explicit_new = bool(re.search(r"新(?:的)?(?:方案|食谱|菜单)|再(?:帮我)?安排|另(?:外|一份)", msg))
    return asks and scope and (explicit_new or not existing)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _get_or_create_conversation(req: ChatRequest, db: Session) -> int:
    if req.conversation_id is not None:
        row = db.execute(
            text("SELECT user_id FROM app.conversation WHERE conversation_id = :cid"),
            {"cid": req.conversation_id},
        ).mappings().first()
        if row is None:
            raise BizError(code=BizCode.NOT_FOUND, message=f"会话不存在: {req.conversation_id}")
        if row["user_id"] != req.user_id:
            raise BizError(code=BizCode.FORBIDDEN, message="会话归属校验失败")
        return req.conversation_id

    cid = db.execute(
        text(
            "INSERT INTO app.conversation (user_id, title) VALUES (:uid, :title) "
            "RETURNING conversation_id"
        ),
        {"uid": req.user_id, "title": req.message[:30]},
    ).scalar_one()
    db.commit()
    return cid


_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s[^<>]*)?>")


def _strip_html_tags(text: str) -> str:
    """P2：落库前最后一道 HTML 护栏（Agent 已流式剥离，这里兜底旧版 Agent / 旁路写入）。"""
    if not text:
        return text
    cleaned = _HTML_TAG_RE.sub("", text)
    if cleaned != text:
        logger.warning("助手正文包含 HTML 标签，落库前已剥离")
    return cleaned


def _save_message(
    conversation_id: int,
    role: str,
    content: str,
    db: Session,
    blocks: list[dict] | None = None,
    sources: list[dict] | None = None,
    sections: list[dict] | None = None,
    disclaimer: str | None = None,
) -> None:
    """消息落库。流式回复在流结束时整段落库，避免每帧一次 INSERT。

    blocks：本轮下发、需随消息持久化的内容型结构化块（meal_card / shopping_list /
    nutrition_report），写入 app.message.structured_output 供历史会话回看还原（IMP-001 方案 A）。
    sources / sections：A10 结构化引用、A12 结构化分节，一并存档，历史回看仍能还原引用卡片。
    """
    # P2：落库前剥离正文里的 HTML 标签（旧版 Agent 可能仍输出 <small> 等）
    content = _strip_html_tags(content or "")
    if not content and not blocks and not sources and not sections and not disclaimer:
        return
    structured = json.dumps(
        {
            "blocks": blocks or [],
            "sources": sources or [],
            "sections": sections or [],
            # P1：医疗免责声明随消息快照落库，历史回看仍能还原成独立脚注
            "disclaimer": disclaimer or "",
        },
        ensure_ascii=False,
    )
    db.execute(
        text(
            "INSERT INTO app.message (conversation_id, role, content, tool_calls, structured_output) "
            "VALUES (:cid, :role, :content, '[]'::jsonb, cast(:structured AS jsonb))"
        ),
        {"cid": conversation_id, "role": role, "content": content, "structured": structured},
    )
    db.commit()


def _load_history(db: Session, conversation_id: int, limit: int = 8) -> list[dict]:
    """读最近 N 轮历史（user/assistant 文本），正序返回，供 Agent 多轮上下文。"""
    rows = db.execute(
        text(
            "SELECT role, content FROM app.message WHERE conversation_id = :cid "
            "AND role IN ('user', 'assistant') AND content IS NOT NULL "
            "ORDER BY message_id DESC LIMIT :limit"
        ),
        {"cid": conversation_id, "limit": limit},
    ).mappings().all()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def _plan_readable(db: Session, plan_id: int, user_id: str) -> bool:
    """方案仍属于该用户且未删除，才可作为 rehydrate 提示注入。"""
    row = db.execute(
        text(
            "SELECT 1 FROM app.meal_plan "
            "WHERE meal_plan_id = :pid AND user_id = :uid AND is_deleted = false"
        ),
        {"pid": plan_id, "uid": user_id},
    ).first()
    return row is not None


def _latest_meal_card_plan_id(db: Session, conversation_id: int) -> int | None:
    """从本会话已落库的 assistant 快照里取最新 meal_card 的 plan id。

    Agent 的方案上下文是进程内内存态（6h TTL / 512 条上限），重启或淘汰后，
    打字式续接、报告、解释这类不带卡片 id 的请求会找不到方案。把最新餐卡的
    meal_plan_id 注入 context，Agent 的 `_context_plan` 会据此从后端重建上下文。
    """
    rows = db.execute(
        text(
            "SELECT structured_output FROM app.message "
            "WHERE conversation_id = :cid AND role = 'assistant' "
            "AND structured_output IS NOT NULL "
            "ORDER BY message_id DESC LIMIT 20"
        ),
        {"cid": conversation_id},
    ).mappings().all()
    for row in rows:
        payload = row["structured_output"]
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                continue
        if not isinstance(payload, dict):
            continue
        for block in payload.get("blocks") or []:
            if not isinstance(block, dict) or block.get("type") != "meal_card":
                continue
            body = block.get("payload") or {}
            pid = body.get("meal_plan_id") or body.get("plan_id")
            if pid in (None, "", 0):
                continue
            try:
                return int(pid)
            except (TypeError, ValueError):
                continue
    return None


def _profile_exists(db: Session, user_id: str) -> bool:
    row = db.execute(
        text("SELECT 1 FROM app.profile WHERE user_id = :uid"), {"uid": user_id}
    ).first()
    return row is not None


def _load_plan_payload(db: Session, plan_id: int, user_id: str) -> dict | None:
    """current_plan 的 payload：复用 API-04 的序列化，保证与 slots 四级出参同构。"""
    try:
        plan = _get_plan(db, plan_id)
    except BizError:
        return None
    if plan.user_id != user_id:
        return None
    return _serialize_plan(plan, db)


def _parse_agent_sse(resp: httpx.Response):
    """逐帧解析 Agent 的 SSE 流，产出 (event, data)。"""
    event = "message"
    data_lines: list[str] = []
    for line in resp.iter_lines():
        if line == "":
            if data_lines:
                raw = "\n".join(data_lines)
                try:
                    yield event, json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning("Agent SSE 帧非 JSON，已丢弃：%s", raw[:120])
                event, data_lines = "message", []
            continue
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].strip())


def _block_to_artifact(block: dict) -> dict | None:
    """单个 Agent block → 契约 artifact；未识别类型返回 None（不伪造、不降级成文本）。"""
    raw_type = block.get("type")
    artifact_type = _ARTIFACT_TYPE_MAP.get(raw_type)
    if artifact_type is None:
        logger.warning(
            "Agent block type=%s 不在 v1.2 四类 artifact 内，已丢弃（待 Agent 岗按输出契约改造）",
            raw_type,
        )
        return None
    # payload 保留 block 原字段，只去掉 type 与 v1 专用标记，避免与 artifact.type 冲突
    payload = {k: v for k, v in block.items() if k not in ("type", "expanded")}
    return {"type": artifact_type, "payload": payload}


def _agent_events(req: ChatRequest, conversation_id: int, token: str | None = None, history: list[dict] | None = None, context: dict | None = None):
    """调用 Agent 服务并产出契约事件。

    yield (event, data)；调用方负责补 conversation_id 与 done。
    Agent 不可达时抛 httpx 的传输异常，由调用方降级。

    token：调用方 JWT 原样透传给 Agent —— Agent 内部还要回调后端 REST
    （档案 / 食材 / 核算 / 生成方案落库），没有它一律 401，会退化成「没有你的档案」。
    history：最近若干轮 user/assistant 文本，透传给 Agent 做多轮上下文。
    """
    settings = get_settings()
    url = settings.AGENT_BASE_URL.rstrip("/") + "/chat"
    body = {
        "user_id": req.user_id,
        "message": req.message,
        "conversation_id": str(conversation_id),
        "token": token,
        "history": history or [],
        "context": context if context is not None else (req.context or {}),
        "silent": bool(req.silent),
    }
    timeout = httpx.Timeout(settings.AGENT_TIMEOUT_S, connect=10.0)
    with httpx.Client(timeout=timeout, trust_env=False) as client:  # 本机互调不走系统代理（否则开 Clash/V2Ray 时 localhost 也被路由导致 502）
        with client.stream("POST", url, json=body) as resp:
            if resp.status_code != 200:
                raise BizError(
                    code=BizCode.AGENT_CALL_FAILED,
                    message=f"Agent 服务返回 HTTP {resp.status_code}",
                )
            for event, data in _parse_agent_sse(resp):
                if event == "message":
                    # A10：sources 可能先于正文单独下发（Agent 检索完即发）。
                    # 原样转成 message 帧给前端，流式期间 [n] 就能渲染成上标，不必等 done。
                    if data.get("sources"):
                        yield "message", {"sources": data["sources"]}
                    if data.get("delta"):
                        yield "message", {"type": "text", "content": data["delta"]}
                    blocks = (data.get("meta") or {}).get("blocks") or []
                    for block in blocks:
                        artifact = _block_to_artifact(block) if isinstance(block, dict) else None
                        if artifact:
                            yield "artifact", artifact
                elif event == "error":
                    yield "error", {
                        "code": int(data.get("code") or BizCode.AGENT_CALL_FAILED),
                        "message": data.get("message") or "Agent 流内报错",
                    }
                elif event == "status":
                    # 过程可见：把 Agent 的「正在读取档案 / 生成方案」等思考步骤透传给前端
                    yield "status", {"stage": data.get("stage", "")}
                elif event == "done":
                    # Agent 的 done 只带自己的 conversation_id / message_id，这里不透传；
                    # B1 / A10 / A12 / P1：suggestions、结构化引用、分节、免责声明由后端自己的 done 下发
                    yield "suggestions", data.get("suggestions") or []
                    yield "sources", data.get("sources") or []
                    yield "sections", data.get("sections") or []
                    yield "disclaimer", data.get("disclaimer") or ""
                # Agent 侧的其它事件（如有）不在契约内，忽略


def _normalize_suggestions(raw) -> list:
    """B1 快捷追问：兼容字符串数组 / 对象数组，原样保留元素形状（对象里的 action 等字段不能被吃掉），最多 4 条。"""
    if isinstance(raw, str):
        v = raw.strip()
        return [v] if v else []
    if not isinstance(raw, list):
        return []
    out: list = []
    seen: set[str] = set()
    for s in raw:
        if isinstance(s, str):
            key, item = s.strip(), s.strip()
        elif isinstance(s, dict):
            key = str(s.get("text") or s.get("label") or s.get("content") or s.get("phrase") or "").strip()
            item = s if key else None
        else:
            continue
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out[:4]


def _extract_bearer(authorization: str | None) -> str | None:
    """从 Authorization 头提取 Bearer token；兼容大小写、前导/多余空格、缺 token。"""
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


@router.post("/chat")
def agent_chat(
    req: ChatRequest,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> StreamingResponse:
    """与营养智能体多轮对话（SSE 流式；会话缺省自动创建）。"""
    token = _extract_bearer(authorization)
    # 身份源对齐（评审 P1）：会话/消息落库、Agent 回调后端 REST 都认同一个身份。
    # token 有效则以 token.sub 为准覆盖 body 的 user_id，避免「会话存 A、方案写 B」静默错位；
    # 无 token 时保持 body 原值（兼容内部调用），非法 token 直接抛 401。
    if token:
        req.user_id = decode_token(token)
    conversation_id = _get_or_create_conversation(req, db)
    history = _load_history(db, conversation_id)
    # 内存态多轮缓解：Agent 重启 / 6h TTL 淘汰后方案上下文会丢。从本会话已落库的
    # meal_card 快照取最新方案 id 注入 context，让 Agent 走已有 _context_plan 重建。
    # 仅对非卡片动作、非「新方案」请求注入，避免把旧方案带进新一轮生成。
    context = dict(req.context or {})
    if (
        not context.get("action")
        and not (context.get("meal_plan_id") or context.get("plan_id"))
        and not _is_new_plan_request(req.message)
    ):
        carried_plan_id = _latest_meal_card_plan_id(db, conversation_id)
        if carried_plan_id is not None and _plan_readable(db, carried_plan_id, req.user_id):
            context["meal_plan_id"] = carried_plan_id
    # 静默动作（换一换 / 确认 / 选用候选）是 UI 按钮点击，不是真实对话轮次，不落库，
    # 避免历史里冒出「更换午餐候选 / 换好啦」这类纯动作轮次（IMP-023 遗留「落库污染」收口）。
    if not req.silent:
        _save_message(conversation_id, "user", req.message, db)

    def _stream():
        finish_reason = "stop"
        meal_plan_id: int | None = None
        assistant_text: list[str] = []
        structured_blocks: list[dict] = []
        suggestions: list = []
        sources: list = []
        sections: list = []
        disclaimer: str = ""

        try:
            # 只有「配餐类请求」才要求档案；知识问答 / 闲聊 / 症状咨询放行（契约 §2.7：
            # 信息不足必须 clarify，但不应把不需要档案的问题也拦下）。
            # 卡片动作（换/选/确认）由 context.action 标识，本身需要已有方案，直接放行。
            is_card_action = bool(context.get("action")) or bool(req.silent)
            if (
                not is_card_action
                and _looks_like_plan_request(req.message)
                and not _profile_exists(db, req.user_id)
                and not _looks_like_profile_input(req.message)
            ):
                # 契约 §2.7：信息不足必须 clarify 追问，不得编造档案。
                # 例外：消息里已带身体指标/目标 → 不拦，交给 Agent 走建档（否则建档入口被堵死）。
                yield _sse(
                    "clarify",
                    {
                        "question": "我先了解一下你的基本情况，才能真正按你配餐：性别、年龄、"
                                    "身高、体重，以及目标（维持/减脂/增肌/控糖/改善肠胃）。"
                                    "直接在这里告诉我也行，或点「去补录」快速填写。",
                        "missing_fields": _REQUIRED_PROFILE_FIELDS,
                    },
                )
                finish_reason = "clarify"
            else:
                # context 指定方案 → 校验归属并回填 done.meal_plan_id。
                # 仅卡片变更动作（换/选/确认）额外下发 current_plan；解释（explain）等只读动作
                # 不再把 current_plan 当聊天卡下发，否则前端会渲染成「当前规划」卡、附在解释回答后面。
                raw_plan_id = context.get("meal_plan_id")
                if raw_plan_id:
                    payload = _load_plan_payload(db, int(raw_plan_id), req.user_id)
                    if payload is None:
                        yield _sse(
                            "error",
                            {
                                "code": int(BizCode.NOT_FOUND),
                                "message": f"方案不存在或不属于当前用户: {raw_plan_id}",
                            },
                        )
                        finish_reason = "error"
                    else:
                        meal_plan_id = payload["meal_plan_id"]
                        if context.get("action") in ("swap_candidate", "choose_candidate", "confirm"):
                            yield _sse("artifact", {"type": "current_plan", "payload": payload})

                if finish_reason != "error":
                    try:
                        for event, data in _agent_events(req, conversation_id, token, history, context):
                            if event == "suggestions":
                                # B1：Agent 的快捷追问，留给后端自己的 done 统一下发
                                suggestions = _normalize_suggestions(data)
                                continue
                            if event == "sources":
                                # A10：结构化引用（title/source/source_id/url/snippet），随 done 下发前端
                                sources = data if isinstance(data, list) else []
                                continue
                            if event == "sections":
                                # A12：结构化分节 {sections:[{title, points[]}]}，随 done 下发前端
                                sections = data if isinstance(data, list) else []
                                continue
                            if event == "disclaimer":
                                # P1：纯文本医疗免责声明，随 done 下发并落库，前端渲染成独立脚注
                                disclaimer = data if isinstance(data, str) else ""
                                continue
                            if event == "message":
                                # A10 提前下发的 sources 也收下，确保 done 缺失时仍能落库
                                if isinstance(data.get("sources"), list):
                                    sources = data["sources"]
                                assistant_text.append(data.get("content") or "")
                            elif event == "artifact":
                                # Agent 生成方案后下发的卡片：把 payload.plan_id 回填到 done，
                                # 前端靠 done.meal_plan_id 跳转 / 换候选 / 固定；不回填就一直是 null
                                artifact_payload = data.get("payload") or {}
                                pid = artifact_payload.get("meal_plan_id") or artifact_payload.get("plan_id")
                                if meal_plan_id is None and pid not in (None, "", 0):
                                    try:
                                        meal_plan_id = int(pid)
                                    except (TypeError, ValueError):
                                        logger.warning("Agent artifact 的 plan_id 非整数：%r", pid)
                                # 内容型块落库：随本轮 assistant 消息一起存快照，供历史回看
                                if data.get("type") in _PERSISTED_ARTIFACT_TYPES:
                                    structured_blocks.append(data)
                            elif event == "error":
                                finish_reason = "error"
                            yield _sse(event, data)
                    except BizError as e:
                        finish_reason = "error"
                        yield _sse("error", {"code": int(e.code), "message": e.message})
                    except httpx.HTTPError as e:
                        # Agent 未启动 / 网络不可达：降级为兜底文本，前端可继续演示
                        logger.warning("Agent 服务不可达（%s），降级为兜底回复", type(e).__name__)
                        if req.silent:
                            finish_reason = "error"
                            yield _sse("error", {"code": int(BizCode.AGENT_CALL_FAILED),
                                                 "message": "Agent 服务不可达，未获操作成功确认，请刷新方案核对。"})
                        else:
                            assistant_text.append(_PLACEHOLDER_REPLY)
                            yield _sse(
                                "message",
                                {"type": "text", "content": _PLACEHOLDER_REPLY},
                            )
        except BizError as e:
            yield _sse("error", {"code": int(e.code), "message": e.message})
            finish_reason = "error"
        except Exception as e:  # noqa: BLE001
            # 流已开始后无法改用 HTTP 状态码，只能以 error 事件收尾（契约 §2.7）
            logger.exception("对话流处理失败")
            yield _sse(
                "error",
                {
                    "code": int(BizCode.AGENT_CALL_FAILED),
                    "message": f"对话流处理失败：{type(e).__name__}",
                },
            )
            finish_reason = "error"
        finally:
            try:
                if not req.silent:
                    _save_message(
                        conversation_id,
                        "assistant",
                        "".join(assistant_text),
                        db,
                        blocks=structured_blocks,
                        sources=sources,
                        sections=sections,
                        disclaimer=disclaimer,
                    )
            except Exception:  # noqa: BLE001
                logger.exception("助手回复落库失败（不影响已下发的流）")
            yield _sse(
                "done",
                {
                    "conversation_id": conversation_id,
                    "meal_plan_id": meal_plan_id,
                    "finish_reason": finish_reason,
                    # B1：快捷追问随 done 下发，前端渲染成气泡下方 chip
                    "suggestions": suggestions,
                    # A10 / A12：结构化引用与分节随 done 下发（前端 chat.js 已消费 payload.sources）
                    "sources": sources,
                    "sections": sections,
                    # P1：医疗免责声明（纯文本），前端渲染成气泡下方独立脚注
                    "disclaimer": disclaimer,
                },
            )

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
