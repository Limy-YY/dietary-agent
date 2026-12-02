"""知识检索接口（T9/T10 / API-15/16）。

API-15：优先走 `knowledge.search_documents` 的 RRF 混合检索（向量路 + 关键词路，
权重 1:1、`k=60`、`top_k=5`、每路池 20）；未配置 `EMBEDDING_API_KEY` 或函数不可用时，
自动退化为纯关键词 RRF；再不行回落进程内关键词兜底。`method` 与 `diag` 如实区分
「函数没部署」「向量没灌」「命中了但被门槛拒绝」「没有可靠结果」四种情况（BUG-032 / IMP-089）。

IMP-089：结果必须过「结果侧双门槛」——关键词兜底有最低分，仅向量命中的条目还要有
标题/正文/aliases 的字面支持或达到强相似度；过不了就返回空 `items`，
`method=no_hit`，不再把弱相关文档交给 Agent 强答。
T10 反向营养：symptom_nutrient_map 表待数据岗补（D3），先走知识库关键词兜底。
"""
import json
import logging
import re

try:  # B4：中文分词。缺包时退 n-gram，不让检索接口因为一个新依赖起不来
    import jieba

    jieba.setLogLevel(60)  # 关掉首次加载词典的日志，避免污染 stderr
except Exception:  # noqa: BLE001
    jieba = None

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.response import ApiResponse, api_success
from app.db import get_db
from app.schemas.agent import RagItem, RagQueryRequest, RagResult, ReverseNutritionRequest, ReverseNutritionResult
from app.services.embedding import embed_text, to_pgvector_literal

router = APIRouter(prefix="/agent", tags=["agent"])

logger = logging.getLogger(__name__)

#: 向量路最低余弦相似度默认值（B5：改由 settings.RAG_MIN_SIMILARITY 提供，此处仅作兜底说明）
_MIN_SIMILARITY = 0.5

#: 查询切片段：空白与中英文标点
_QUERY_SPLIT = re.compile(r"[\s,，。、；;：:？?！!（）()\[\]【】\"'“”‘’·/]+")
_CJK = re.compile(r"[\u4e00-\u9fff]")
#: 中文停用词：问句骨架，只参与召回、不参与打分（避免「每天/多少」把无关文档顶上来）
_CJK_STOP_WORDS = {
    "请问", "怎么", "怎样", "如何", "多少", "什么", "哪些", "哪个", "为什么", "是否",
    "能不能", "可以", "应该", "需要", "推荐", "合适", "一天", "每天", "每日", "一次",
    "我", "你", "他", "她", "的", "了", "吗", "呢", "啊", "和", "与", "及", "或",
    "在", "是", "有", "要", "吃", "这", "那", "一些", "比较", "告诉", "建议", "请",
    "告诉我", "问题", "情况", "时候", "一般", "大概", "左右",
}

#: IMP-089：营养领域的泛词。它们可以参与召回，但不能单独证明「文档在讲用户问的东西」，
#: 否则「地中海饮食靠谱吗」会靠一个「饮食」命中一堆无关文档。
_GENERIC_QUERY_TERMS = {
    "饮食", "营养", "食物", "食品", "健康", "影响", "关系", "作用", "功效",
    "搭配", "建议", "注意", "适合", "好处", "坏处", "改善", "控制", "替代",
    "提高", "降低", "怎么", "怎样", "如何", "什么", "哪些", "多少",
    "需要", "应该", "可以", "吃", "喝", "补",
}


def _tokenize(query: str) -> list[str]:
    """把查询切成检索词（B4）。

    英文/数字按标点切；中文优先 jieba 精确分词，缺包时退 2 字 n-gram。
    某中文片段滤完停用词后若只剩单字（如「钙每天补多少」→ 钙 / 每天 / 补 / 多少），
    保留全部切词：宁可多召回也不丢实词，停用词在打分阶段不计分，不会抬高噪声。
    """
    terms: list[str] = []
    for part in _QUERY_SPLIT.split(query or ""):
        if not part:
            continue
        if not _CJK.search(part):
            terms.append(part)
            continue
        if jieba is not None:
            words = [w for w in jieba.cut_for_search(part) if w.strip()]
        else:
            words = [part[i:i + 2] for i in range(max(len(part) - 1, 1))]
        strong = [w for w in words if len(w) >= 2 and w not in _CJK_STOP_WORDS]
        if strong:
            terms.extend(strong)
            # 单字实词也带上：中文营养素名（钙/铁/锌）和英文代号（维生素D 的 D）都是单字
            terms.extend(
                w for w in words
                if len(w) == 1 and w not in _CJK_STOP_WORDS and w.isalnum()
                and w.lower() not in ("a", "i")
            )
        else:
            terms.extend(words)

    seen: set[str] = set()
    out: list[str] = []
    for t in terms:
        t = t.strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out[:12]


def _score_terms(
    terms: list[str], title: str, content: str, category: str, aliases: str = ""
) -> float:
    """命中度打分：title 0.9 / aliases 0.8 / content 0.7 / category 0.5，取实词均值。

    停用词只召回不计分；实词全不命中返回 0（该文档直接不进结果）。
    IMP-089：加入 aliases，保证「隔夜菜」这类只命中别名的查询在关键词兜底里也能过门槛。
    """
    title = (title or "").lower()
    content = (content or "").lower()
    category = (category or "").lower()
    aliases = (aliases or "").lower()
    weights: list[float] = []
    for t in terms:
        if t in _CJK_STOP_WORDS:
            continue
        t = t.lower()
        if t in title:
            weights.append(0.9)
        elif t in aliases:
            weights.append(0.8)
        elif t in category:
            weights.append(0.5)
        elif t in content:
            weights.append(0.7)
        else:
            weights.append(0.0)
    return round(sum(weights) / len(weights), 6) if weights else 0.0


def _nutrient_names(query: str, db: Session) -> list[str]:
    """取查询命中的营养素主名；识别失败不影响检索主流程（也方便单测用假 DB）。"""
    try:
        return [
            str(h.get("name_zh") or "").split("（")[0].strip()
            for h in _match_nutrients(query, db)
        ]
    except Exception:  # noqa: BLE001
        return []


def _specific_terms(query: str, nutrient_names: list[str]) -> list[str]:
    """IMP-089：可用于「字面支持」判断的实词。

    去掉停用词与营养领域泛词；营养素名（含单字「钙/铁/锌」）单独补回。
    """
    terms = [
        t for t in _tokenize(query)
        if t not in _CJK_STOP_WORDS and t not in _GENERIC_QUERY_TERMS
    ]
    terms.extend(n for n in nutrient_names if n and n in (query or ""))
    seen: set[str] = set()
    out: list[str] = []
    for t in terms:
        t = (t or "").strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _meta_aliases(meta: dict | str | None) -> list[str]:
    """从 knowledge_doc.meta_data 取 aliases/keywords；兼容 JSON 字符串。"""
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except ValueError:
            meta = {}
    meta = meta if isinstance(meta, dict) else {}
    out: list[str] = []
    for key in ("aliases", "keywords"):
        value = meta.get(key)
        if isinstance(value, list):
            out.extend(
                str(v) for v in value
                if v and str(v) not in _GENERIC_QUERY_TERMS
            )
    return out


def _doc_supports(
    query: str,
    terms: list[str],
    nutrient_names: list[str],
    title: str,
    content: str,
    meta: dict | str | None,
) -> bool:
    """文档是否真的在讲用户问的东西（IMP-089 字面支持门槛）。

    三条任一成立即可：
    1. 文档 aliases/keywords 里有词（≥2 字）原样出现在 query 里（「隔夜菜」「减脂」靠这条）；
    2. 查询命中的营养素名出现在标题/正文里（「钙每天多少」靠这条）；
    3. 查询实词出现在标题/正文里（「痛风」「骨质疏松」靠这条）。
    """
    query_l = (query or "").lower()
    hay = f"{title or ''}\n{content or ''}".lower()

    aliases = _meta_aliases(meta)
    if any(len(a) >= 2 and a.lower() in query_l for a in aliases):
        return True

    raw = f"{title or ''}\n{content or ''}"
    if any(n and n in raw for n in nutrient_names):
        return True

    return any(t.lower() in hay for t in terms)


def _search_knowledge(
    query: str,
    top_k: int,
    db: Session,
    nutrient_names: list[str] | None = None,
) -> list[RagItem]:
    """关键词检索（B4 重写）：knowledge_doc 为主，nutrient_knowledge 补位。

    旧实现按空格分词 + 整串 `ILIKE '%整句%'` + AND 语义，中文无空格查询必然 0 命中。
    现在：jieba 分词 → `ILIKE` OR 召回 → Python 侧按命中度排序，命中实词为 0 的被丢弃。
    """
    terms = _tokenize(query)
    if not terms:
        return []
    n = len(terms)
    settings = get_settings()
    if nutrient_names is None:
        nutrient_names = _nutrient_names(query, db)
    support_terms = _specific_terms(query, nutrient_names)

    # 中文问句没有空格，不能把整句当成一个 AND 关键词：先按分词结果 OR 召回，
    # 再给「别名 / 标题整串出现在问句里」的文档加权（沿用主线的别名匹配思路）。
    where = " OR ".join(
        f"(title ILIKE :w{i} OR content ILIKE :w{i} OR category ILIKE :w{i})"
        for i in range(len(terms))
    )
    alias_match = (
        "EXISTS (SELECT 1 FROM jsonb_array_elements_text("
        "COALESCE(meta_data -> 'aliases', '[]'::jsonb)) AS a(value) "
        "WHERE length(a.value) >= 2 AND :query ILIKE '%' || a.value || '%')"
    )
    title_in_query = "(length(title) >= 2 AND :query ILIKE '%' || title || '%')"
    rows = db.execute(
        text(
            f"SELECT knowledge_doc_id, title, content, category, source, source_id, meta_data, "
            f"       NULLIF(meta_data ->> 'source_url', '') AS source_url, "
            f"       (CASE WHEN {alias_match} THEN 1.0 "
            f"        WHEN {title_in_query} THEN 0.95 ELSE 1.0 END) AS boost "
            f"FROM knowledge.knowledge_doc "
            f"WHERE NOT is_deleted AND ({where} OR {alias_match} OR {title_in_query}) "
            f"LIMIT 300"
        ),
        {"query": query, **{f"w{i}": f"%{t}%" for i, t in enumerate(terms)}},
    ).mappings().all()

    scored = [
        (
            _score_terms(
                terms, r["title"], r["content"], r["category"],
                " ".join(_meta_aliases(r.get("meta_data"))),
            ) * float(r["boost"] or 1.0),
            r,
        )
        for r in rows
    ]
    # IMP-089：先过最低分，再过「字面支持」，只有泛词命中/无关文档不进入结果。
    threshold = settings.RAG_KEYWORD_MIN_SCORE if settings.RAG_GATE_ENABLED else 0.0
    scored = [s for s in scored if s[0] > threshold]
    if settings.RAG_GATE_ENABLED:
        scored = [
            (s, r) for s, r in scored
            if _doc_supports(
                query, support_terms, nutrient_names,
                r["title"], r["content"], r.get("meta_data"),
            )
        ]
    scored.sort(key=lambda x: (-x[0], x[1]["knowledge_doc_id"]))
    items = [
        RagItem(
            doc_id=str(r["knowledge_doc_id"]),
            title=r["title"],
            content=r["content"],
            source=r["source"],
            source_id=r["source_id"],
            source_url=r["source_url"],
            category=r["category"],
            score=s,
            kind="doc",
        )
        for s, r in scored[:top_k]
    ]

    if len(items) < top_k:
        nwhere = " OR ".join(
            f"(payload::text ILIKE :w{i} OR nutrient_id ILIKE :w{i})" for i in range(len(terms))
        )
        nrows = db.execute(
            text(
                f"SELECT nutrient_id, payload::text AS content, "
                f"COALESCE(payload ->> 'name', nutrient_id) AS name_zh "
                f"FROM knowledge.nutrient_knowledge "
                f"WHERE {nwhere} LIMIT 100"
            ),
            {f"w{i}": f"%{t}%" for i, t in enumerate(terms)},
        ).mappings().all()
        nscored = [
            (_score_terms(terms, r["name_zh"], r["content"], ""), r) for r in nrows
        ]
        nscored = [s for s in nscored if s[0] > threshold]
        nscored.sort(key=lambda x: (-x[0], x[1]["nutrient_id"]))
        items.extend(
            RagItem(
                title=f"营养素知识：{r['name_zh']}",
                content=r["content"],
                score=s,
                kind="nutrient",
            )
            for s, r in nscored[: top_k - len(items)]
        )
    return items


def _embedding_stats(db: Session) -> dict:
    """知识库向量就绪统计，只服务 diag，失败不影响检索主流程。"""
    try:
        row = db.execute(
            text(
                "SELECT count(*) FILTER (WHERE embedding IS NOT NULL) AS with_emb, "
                "       count(*) AS total_docs "
                "FROM knowledge.knowledge_doc WHERE NOT is_deleted"
            )
        ).one()
        return {"with_emb": int(row[0]), "total_docs": int(row[1])}
    except Exception as exc:  # noqa: BLE001
        logger.warning("向量就绪统计失败：%s", exc)
        db.rollback()
        return {"with_emb": None, "total_docs": None}


def _search_hybrid(query: str, top_k: int, db: Session) -> tuple[list[RagItem], str, dict]:
    """RRF 混合检索（`knowledge.search_documents`），不可用时回落关键词兜底。

    返回 `(items, method, diag)`。`method` 只描述「实际走了哪条路、有没有可靠命中」：

    - `hybrid_rrf`：有查询向量，向量 + 文本双路融合且有条目通过相关性门槛；
    - `rrf_text_only`：查询向量缺失/为空，只剩文本 RRF；
    - `keyword_fallback`：混合检索没命中/全被门槛拒绝，但关键词兜底有条目通过门槛；
    - `no_hit`：门槛后没有可靠结果，`items` 为空（IMP-089 前这里可能带弱相关噪声）；
    - `func_missing`：`search_documents` 不可用（函数未部署 / 权限 / 维度不符），回落进程内关键词。

    `diag` 固定带 `has_query_vector`、`with_emb`、`total_docs`，以及 `gate`/`rejected`，
    用来把「函数缺失」「向量未灌」「命中了但被门槛拒绝」分开（BUG-032 / IMP-089）。
    """
    settings = get_settings()
    embedding = embed_text(query)
    diag = {"has_query_vector": embedding is not None, **_embedding_stats(db)}
    diag["gate"] = {
        "enabled": settings.RAG_GATE_ENABLED,
        "keyword_min_score": settings.RAG_KEYWORD_MIN_SCORE,
        "strong_sim": settings.RAG_STRONG_SIM,
    }
    nutrient_names = _nutrient_names(query, db)
    support_terms = _specific_terms(query, nutrient_names)
    # 多取一倍再过滤，避免门槛把 top_k 削到只剩一两条。
    fetch_k = max(top_k, top_k * settings.RAG_GATE_POOL_MULTIPLIER)
    sql = text(
        "SELECT s.knowledge_doc_id, s.title, s.category, s.content, s.score, "
        "       s.vector_rank, s.text_rank, s.vector_similarity, "
        "       d.source, d.source_id, d.meta_data, "
        "       NULLIF(d.meta_data ->> 'source_url', '') AS source_url "
        "FROM knowledge.search_documents("
        "CAST(:q AS text), CAST(:emb AS vector), "
        "CAST(:limit AS integer), CAST(:min_sim AS numeric), CAST(:rrf_k AS integer)) s "
        "JOIN knowledge.knowledge_doc d ON d.knowledge_doc_id = s.knowledge_doc_id "
        "ORDER BY s.score DESC, s.knowledge_doc_id"
    )
    try:
        rows = db.execute(
            sql,
            {
                "q": query,
                "emb": to_pgvector_literal(embedding),
                "limit": fetch_k,
                "min_sim": settings.RAG_MIN_SIMILARITY,
                "rrf_k": settings.RAG_RRF_K,
            },
        ).mappings().all()
    except Exception as exc:  # noqa: BLE001 —— 退化路径不能把检索接口打挂
        # 函数未部署 / 权限不足 / 维度不符：回到进程内关键词兜底，不影响出参结构
        logger.warning("search_documents 不可用，回落关键词兜底：%s", exc)
        db.rollback()
        return _search_knowledge(query, top_k, db, nutrient_names), "func_missing", diag

    accepted: list[tuple[dict, float | None]] = []
    rejected = 0
    for r in rows:
        sim = float(r["vector_similarity"]) if r.get("vector_similarity") is not None else None
        text_hit = r.get("text_rank") is not None
        vector_hit = r.get("vector_rank") is not None
        keep = True
        if settings.RAG_GATE_ENABLED and vector_hit and not text_hit:
            # 仅向量命中：必须有字面支持，或相似度高到足以独立成立。
            supports = _doc_supports(
                query, support_terms, nutrient_names,
                r["title"] or "", r["content"] or "", r.get("meta_data"),
            )
            keep = supports or (sim is not None and sim >= settings.RAG_STRONG_SIM)
        if keep:
            accepted.append((r, sim))
        else:
            rejected += 1
    diag["rejected"] = rejected

    if not accepted:
        # 两路都没命中，或命中项全被门槛拒绝：回落进程内关键词兜底。
        fallback = _search_knowledge(query, top_k, db, nutrient_names)
        if settings.RAG_GATE_ENABLED:
            return fallback, ("keyword_fallback" if fallback else "no_hit"), diag
        return fallback, "no_hit", diag

    items = [
        RagItem(
            doc_id=str(r["knowledge_doc_id"]),
            title=r["title"] or "",
            content=r["content"] or "",
            source=r["source"],
            source_id=r["source_id"],
            source_url=r["source_url"],
            category=r["category"],
            score=float(r["score"]) if r["score"] is not None else None,
            vector_similarity=sim,
            kind="doc",
        )
        for r, sim in accepted[:top_k]
    ]
    return items, ("hybrid_rrf" if embedding is not None else "rrf_text_only"), diag

#: B7 营养参考值召回：默认取成人 18-29 岁层（rag-query 无 user_id，不做个性化）
_REFERENCE_DEFAULT_AGE_GROUP = "18-29"
_REFERENCE_SOURCE_NAME = "中国营养学会《中国居民膳食营养素参考摄入量（2023版）》"
_REFERENCE_SOURCE_ID = "DRIs 2023"


def _match_nutrients(query: str, db: Session) -> list[dict]:
    """从查询文本识别营养素（确定性匹配，不做模糊）。

    命中规则：`core.nutrient.name_zh` 括号外主名（如「维生素B1（硫胺素）」→「维生素B1」）
    出现在查询里；否则用 `knowledge.nutrient_knowledge.payload.aliases` 兜底，
    别名限定 ≥2 字符，避免「Ca」「B1」这类短串误命中无关文本。
    """
    rows = db.execute(
        text(
            "SELECT n.nutrient_id, n.name_zh, n.unit, "
            "       COALESCE(k.payload -> 'aliases', '[]'::jsonb) AS aliases "
            "FROM core.nutrient n "
            "LEFT JOIN knowledge.nutrient_knowledge k ON k.nutrient_id = n.nutrient_id"
        )
    ).mappings().all()

    hits: list[dict] = []
    for r in rows:
        name_zh = (r["name_zh"] or "").strip()
        base = name_zh.split("（")[0].strip()
        matched = bool(base) and base in query
        if not matched:
            for alias in (r["aliases"] or []):
                alias = str(alias).strip()
                if len(alias) >= 2 and alias in query:
                    matched = True
                    break
        if matched:
            hits.append({"nutrient_id": r["nutrient_id"], "name_zh": name_zh, "unit": r["unit"]})
    return hits


def _fmt_num(v) -> str:
    """数值格式化：800.0 → 800，0.75 → 0.75。"""
    if v is None:
        return ""
    f = float(v)
    return str(int(f)) if f == int(f) else f"{f:g}"


def _search_nutrient_reference(query: str, db: Session) -> list[RagItem]:
    """B7：营养参考值召回路。命中营养素时查 `core.nutrient_reference`。

    取成人 18-29 岁层；男/女数值一致时合并为一条「成人」，不一致时按性别各出一条。
    数值全部取自库，不在此处推算或补默认值。
    """
    items: list[RagItem] = []
    for n in _match_nutrients(query, db):
        rows = db.execute(
            text(
                "SELECT sex, age_group, reference_type, value, ul_value "
                "FROM core.nutrient_reference "
                "WHERE nutrient_id = :nid "
                "ORDER BY age_min_months, sex, age_group"
            ),
            {"nid": n["nutrient_id"]},
        ).mappings().all()
        if not rows:
            # 库内无该营养素的 RNI/AI 行（当前 8 种：叶酸/ω-3/B12/B5/B6/B7/D/K）。
            # 给一条显式「暂无数据」提示且不返回任何数值，避免 Agent 编造，
            # 也避免把 nutrient_knowledge 的科普文案当成参考量引用。
            items.append(
                RagItem(
                    doc_id=f"notice:no-reference:{n['nutrient_id']}",
                    title=f"{n['name_zh']}：库内暂无参考值",
                    content=(
                        f"{n['name_zh']} 的 RNI/AI 参考摄入量尚未入库，本节不给数值。"
                        "需要按参考量安排摄入时，请以《中国居民膳食营养素参考摄入量（2023）》原文为准。"
                    ),
                    source=_REFERENCE_SOURCE_NAME,
                    source_id=_REFERENCE_SOURCE_ID,
                    category="营养参考值",
                    kind="notice",
                )
            )
            continue

        # 代表层取成人 18-29（rag-query 无 user_id，不做个性化）；无该层时退到全量首层
        adult = [r for r in rows if r["age_group"] == _REFERENCE_DEFAULT_AGE_GROUP] or rows

        # 年龄分层全量随 reference.layers 一并返回，供 Agent 按用户年龄/孕哺期取用
        layers = [
            {
                "age_group": r["age_group"],
                "sex": r["sex"],
                "reference_type": r["reference_type"],
                "value": float(r["value"]),
                "ul": float(r["ul_value"]) if r["ul_value"] is not None else None,
            }
            for r in rows
        ]

        unit = n["unit"] if n["unit"] and n["unit"] != "未提供" else ""
        by_value: dict[tuple, list] = {}
        for r in adult:
            key = (r["reference_type"], _fmt_num(r["value"]), _fmt_num(r["ul_value"]))
            by_value.setdefault(key, []).append(r)

        groups: list[tuple[str, list]] = []
        if len(by_value) == 1:
            groups.append(("成人", next(iter(by_value.values()))))
        else:
            for _key, rs in by_value.items():
                label = {"male": "男", "female": "女"}.get(rs[0]["sex"], rs[0]["sex"])
                groups.append((label, rs))

        for idx, (label, rs) in enumerate(groups):
            r = rs[0]
            rt = r["reference_type"]
            value = _fmt_num(r["value"])
            ul = _fmt_num(r["ul_value"])
            age = r["age_group"]
            who = "成人" if label == "成人" else f"{label}性"
            headline = f"{who}（{age}岁）每天 {value} {unit}".strip()
            content = f"{rt} {value} {unit}/天".strip()
            if ul:
                content += f"；UL（可耐受最高摄入量）{ul} {unit}/天"
            ref = {
                "nutrient_id": n["nutrient_id"],
                "name_zh": n["name_zh"],
                "unit": unit,
                "age_group": age,
                "sex": "both" if label == "成人" else r["sex"],
                "reference_type": rt,
                "value": float(r["value"]),
                "ul": float(r["ul_value"]) if r["ul_value"] is not None else None,
                "headline": headline,
            }
            # 分层只挂第一条，避免同营养素多条 item 各自重复一份全量
            if idx == 0:
                ref["layers"] = layers
            items.append(
                RagItem(
                    title=f"营养参考值：{n['name_zh']}（{label}）",
                    content=content,
                    source=_REFERENCE_SOURCE_NAME,
                    source_id=_REFERENCE_SOURCE_ID,
                    category="营养参考值",
                    kind="reference",
                    reference=ref,
                )
            )
    return items


#: IMP-088 食材成分召回：泛化别名不参与匹配，避免「少盐/少油」被当成食材查询。
_FOOD_GENERIC_ALIASES = {"盐", "油", "糖", "水", "醋", "酱", "米", "面", "食盐"}
#: 命中片段后紧跟这些字时按「菜品」处理，不返回生食材成分（如「鸡蛋羹」）。
_FOOD_DISH_SUFFIXES = set("羹炒汤粥饭面饼饺包")
#: 烹饪/动作词：整句是「怎么做/怎么吃/放多少」时交给知识文档或方案/报告，不按生食材答。
#: 注意不要收录单字「吃/喝」，否则「菠菜和豆腐能一起吃吗」这类搭配问题会被误跳过。
_FOOD_COOKING_RE = re.compile(r"炒|蒸|煮|炖|煎|炸|烤|拌|焖|烧|卤|腌|放|加|做|怎么吃|怎么喝|用来做")
#: 非饮食上下文（科技产品/价格/购买）：避免「苹果手机值得买吗」命中苹果成分。
_FOOD_NON_FOOD_RE = re.compile(r"手机|电脑|平板|耳机|手表|相机|汽车|股票|基金|电影|游戏|软件|应用|公司|价格|多少钱|值得买|划算|便宜")
#: 成分/数量线索：没有线索时只允许整串等于食材名（用户只打「菠菜」），避免泛词误命中。
_FOOD_CUE_RE = re.compile(
    r"含|多少|几|营养|成分|热量|卡路里|能量|蛋白|脂肪|碳水|纤维|"
    r"钙|铁|锌|硒|碘|钾|钠|镁|维生素|胆固醇|嘌呤|克|g|mg|吃|喝|好|适合|推荐|可以"
)
_FOOD_QUALITY_ZH = {"official": "官方", "approx": "估算", "check": "待核查"}

#: 宏量字段：前端按「宏量 / 矿物质与维生素」分组展示。
_FOOD_MACRO_KEYS = {"energy_kcal", "protein_g", "fat_g", "carbohydrate_g", "fiber_g"}

#: 食材成分展示字段：(取值键, 中文名, 单位)。顺序固定，null 不输出。
_FOOD_FIELDS = (
    ("energy_kcal", "能量", "kcal"),
    ("protein_g", "蛋白质", "g"),
    ("fat_g", "脂肪", "g"),
    ("carbohydrate_g", "碳水", "g"),
    ("fiber_g", "膳食纤维", "g"),
    ("calcium_mg", "钙", "mg"),
    ("iron_mg", "铁", "mg"),
    ("zinc_mg", "锌", "mg"),
    ("selenium_ug", "硒", "μg"),
    ("vitamin_a_ug", "维生素 A", "μg RAE"),
    ("vitamin_c_mg", "维生素 C", "mg"),
    ("sodium_mg", "钠", "mg"),
    ("potassium_mg", "钾", "mg"),
    ("magnesium_mg", "镁", "mg"),
    ("cholesterol_mg", "胆固醇", "mg"),
)


def _as_number(value) -> float | None:
    """None/空串保持 None（null≠0）；数字字符串转 float。"""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _match_foods(query: str, db: Session, limit: int = 2) -> list[dict]:
    """从查询文本识别食材（确定性匹配），返回带营养字段的行。

    只查 `core.ingredient` 活跃行；名称/别名子串匹配，≥2 字才做子串，1 字仅整串相等。
    菜品后缀（鸡蛋羹）与烹饪/动作词（菠菜怎么炒）不返回食材成分。
    """
    q = (query or "").strip()
    if not q or _FOOD_COOKING_RE.search(q) or _FOOD_NON_FOOD_RE.search(q):
        return []
    q_l = q.lower()
    has_cue = bool(_FOOD_CUE_RE.search(q_l))
    rows = db.execute(
        text(
            "SELECT i.food_id, i.name, i.aliases, i.category, i.state, "
            "       i.edible_portion_pct, i.energy_kcal, i.protein_g, i.fat_g, "
            "       i.carbohydrate_g, i.fiber_g, i.sodium_mg, i.potassium_mg, "
            "       i.calcium_mg, i.magnesium_mg, i.cholesterol_mg, i.sfa_g, "
            "       i.micro_nutrients, i.allergens, i.allergen_status, i.purine_level, "
            "       i.data_quality, i.source_url, "
            "       COALESCE(ds.source_name, '中国食物成分查询平台') AS source_name "
            "FROM core.ingredient i "
            "LEFT JOIN core.data_source ds ON ds.source_id = i.source_id "
            "WHERE NOT i.is_deleted"
        )
    ).mappings().all()

    hits: list[tuple[int, int, dict]] = []
    seen: set[str] = set()
    for row in rows:
        r = dict(row)
        food_id = str(r.get("food_id") or "")
        if not food_id or food_id in seen:
            continue
        candidates: list[str] = [str(r.get("name") or "").strip()]
        candidates.extend(str(a).strip() for a in (r.get("aliases") or []) if str(a).strip())
        best: tuple[int, str] | None = None
        for cand in candidates:
            if not cand or cand in _FOOD_GENERIC_ALIASES:
                continue
            cand_l = cand.lower()
            # 没有成分/数量线索时只认整串食材名（如用户只打「菠菜」），避免「苹果手机」类误命中。
            if not has_cue and q_l != cand_l:
                continue
            if len(cand) < 2:
                if q_l == cand_l:
                    best = (0, cand)
                continue
            pos = q_l.find(cand_l)
            if pos < 0:
                continue
            after = q_l[pos + len(cand_l): pos + len(cand_l) + 1]
            if after and after in _FOOD_DISH_SUFFIXES:
                continue
            # 同一食材多个候选命中时取最长（最具体）的候选。
            if best is None or len(cand) > len(best[1]):
                best = (pos, cand)
        if best is not None:
            hits.append((best[0], -len(best[1]), r))
            seen.add(food_id)

    hits.sort(key=lambda h: (h[0], h[1], str(h[2].get("food_id") or "")))
    return [r for _, _, r in hits[: max(1, limit)]]


def _food_values(row: dict) -> dict:
    """把关系列 + micro_nutrients 摊平成统一数值字典；null 保持 None。"""
    micro = row.get("micro_nutrients") or {}
    if not isinstance(micro, dict):
        micro = {}
    values = {
        "energy_kcal": _as_number(row.get("energy_kcal")),
        "protein_g": _as_number(row.get("protein_g")),
        "fat_g": _as_number(row.get("fat_g")),
        "carbohydrate_g": _as_number(row.get("carbohydrate_g")),
        "fiber_g": _as_number(row.get("fiber_g")),
        "sodium_mg": _as_number(row.get("sodium_mg")),
        "potassium_mg": _as_number(row.get("potassium_mg")),
        "calcium_mg": _as_number(row.get("calcium_mg")),
        "magnesium_mg": _as_number(row.get("magnesium_mg")),
        "cholesterol_mg": _as_number(row.get("cholesterol_mg")),
    }
    for key in ("iron_mg", "zinc_mg", "selenium_ug", "vitamin_a_ug", "vitamin_c_mg"):
        values[key] = _as_number(micro.get(key))
    return values


def _search_food_composition(query: str, db: Session, limit: int = 2) -> list[RagItem]:
    """IMP-088：食材每 100g 可食部成分召回路。

    数值全部来自 `core.ingredient`，不在此处推算；`None` 不输出，避免 null 被当 0。
    查询失败按无命中处理，不影响 rag-query 主流程。
    """
    try:
        matched = _match_foods(query, db, limit=limit)
    except Exception as exc:  # noqa: BLE001
        logger.warning("食材成分查询失败，按无命中处理：%s", exc)
        db.rollback()
        return []

    items: list[RagItem] = []
    for r in matched:
        name = str(r.get("name") or "").strip()
        food_id = str(r.get("food_id") or "")
        state = str(r.get("state") or "").strip()
        basis_label = "生重" if state in ("", "生") else state
        values = _food_values(r)
        headline = f"{name}（每 100g 可食部，{basis_label}）"

        # 结构化展示：前端按 group 分组渲染两列，避免把长句塞进气泡。
        display = [
            {
                "key": key,
                "label": label,
                "value": values[key],
                "unit": unit,
                "group": "macro" if key in _FOOD_MACRO_KEYS else "micro",
            }
            for key, label, unit in _FOOD_FIELDS
            if values.get(key) is not None
        ]
        missing_keys = [key for key, _, _ in _FOOD_FIELDS if values.get(key) is None]
        missing_labels = [label for key, label, _ in _FOOD_FIELDS if values.get(key) is None]

        # content 同时服务 LLM 材料与旧客户端兜底：按「宏量 / 矿物质与维生素」换行，
        # 比一行分号串更易读；headline 仍是第一行，保证引用摘录是 content 子串。
        macro_parts = [
            f"{label} {_fmt_num(values[key])} {unit}"
            for key, label, unit in _FOOD_FIELDS
            if key in _FOOD_MACRO_KEYS and values.get(key) is not None
        ]
        micro_parts = [
            f"{label} {_fmt_num(values[key])} {unit}"
            for key, label, unit in _FOOD_FIELDS
            if key not in _FOOD_MACRO_KEYS and values.get(key) is not None
        ]
        lines = [headline]
        if macro_parts:
            lines.append("宏量：" + " · ".join(macro_parts))
        if micro_parts:
            lines.append("矿物质与维生素：" + " · ".join(micro_parts))
        if not macro_parts and not micro_parts:
            lines.append("库内暂无可用数值。")
        quality = str(r.get("data_quality") or "").strip()
        quality_line = (
            f"数据质量：{quality}（{_FOOD_QUALITY_ZH.get(quality, quality)}）"
            if quality else "数据质量：未标注"
        )
        if missing_keys:
            quality_line += "；部分营养素未测定"
        lines.append(quality_line + "。")
        content = "\n".join(lines)

        food = {
            "food_id": food_id,
            "name": name,
            "state": state or None,
            "basis": "per_100g_edible",
            "headline": headline,
            "edible_portion_pct": _as_number(r.get("edible_portion_pct")),
            "data_quality": quality or None,
            "source_url": r.get("source_url"),
            "display": display,
            "missing": missing_keys,
            "missing_labels": missing_labels,
            **values,
        }
        items.append(
            RagItem(
                doc_id=f"food:{food_id}",
                title=f"食材成分：{name}",
                content=content,
                source=str(r.get("source_name") or "中国食物成分查询平台"),
                source_id=food_id or None,
                source_url=r.get("source_url"),
                category="食材成分",
                score=None,
                kind="food",
                food=food,
            )
        )
    return items


@router.post("/rag-query")
def rag_query(req: RagQueryRequest, db: Session = Depends(get_db)) -> ApiResponse[RagResult]:
    """RAG 知识库检索（RRF 混合检索，兼容关键词退化；每条带 doc_id 溯源）。

    B7：命中营养素时先去 `core.nutrient_reference` 取定量参考值（kind=reference）；
    IMP-088：命中食材时先取 `core.ingredient` 每 100g 成分（kind=food）；
    再按原检索顺序补齐文档，总量仍受 `top_k` 约束。
    """
    items, method, diag = _search_hybrid(req.query, req.top_k, db)
    foods = _search_food_composition(req.query, db, limit=min(2, req.top_k))
    refs = _search_nutrient_reference(req.query, db)
    diag = dict(diag or {})
    diag["food_hits"] = len(foods)
    diag["reference_hits"] = len(refs)
    if foods or refs:
        # 文档路为空、但结构化召回命中：method 如实标注，避免 no_hit 与「items 非空」矛盾。
        if not items:
            diag["doc_method"] = method
            if foods and refs:
                method = "food_reference_only"
            elif foods:
                method = "food_only"
            else:
                method = "reference_only"
        items = (foods + refs + items)[: req.top_k]
    return api_success(RagResult(items=items, method=method, diag=diag))


def _search_symptom_map(symptoms: str, db: Session) -> list[RagItem]:
    """确定性反向营养映射（症状 → 营养素）：查 core.symptom_nutrient_map。

    按 symptom 与 aliases 子串命中输入症状文本；仅取 is_active 记录（数据岗审核后置 active）。
    命中条目映射成 RagItem：title=「症状→营养素」、content=advice（措辞已含「可能…建议就医」）、
    source 取 core.data_source，供 Agent「可溯源」标注。
    """
    symptoms = (symptoms or "").strip()
    if not symptoms:
        return []
    rows = db.execute(
        text(
            "SELECT m.symptom_nutrient_map_id, m.symptom, m.aliases, m.nutrient_id, "
            "       m.advice, m.evidence_level, m.source_id, ds.source_name, ds.source_url "
            "FROM core.symptom_nutrient_map m "
            "LEFT JOIN core.data_source ds ON ds.source_id = m.source_id "
            "WHERE m.is_active"
        )
    ).mappings().all()
    items: list[RagItem] = []
    for r in rows:
        terms = [r["symptom"]] + list(r["aliases"] or [])
        if not any(t and t in symptoms for t in terms):
            continue
        items.append(
            RagItem(
                doc_id=str(r["symptom_nutrient_map_id"]),
                title=f"{r['symptom']} → {r['nutrient_id']}",
                content=r["advice"],
                source=r["source_name"],
                source_id=str(r["source_id"]) if r["source_id"] is not None else None,
                source_url=r["source_url"],
                category="symptom_nutrient_map",
                kind="symptom",
            )
        )
    return items


@router.post("/reverse-nutrition")
def reverse_nutrition(
    req: ReverseNutritionRequest, db: Session = Depends(get_db)
) -> ApiResponse[ReverseNutritionResult]:
    """反向营养推理（症状 → 营养素）：优先查 core.symptom_nutrient_map（确定性映射），
    未命中时回落知识库关键词兜底；结果仅作线索，不得直接作为诊断依据。"""
    items = _search_symptom_map(req.symptoms, db)
    if items:
        return api_success(
            ReverseNutritionResult(
                items=items,
                method="symptom_map",
                note="命中反向营养映射（symptom_nutrient_map）；结果仅作参考线索，不构成医学诊断。",
            )
        )
    items = _search_knowledge(req.symptoms, req.top_k, db)
    return api_success(
        ReverseNutritionResult(
            items=items,
            method="keyword_fallback",
            note="未命中反向营养映射，回落知识库关键词兜底；结果仅作参考线索，不构成医学诊断。",
        )
    )
