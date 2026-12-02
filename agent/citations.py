# -*- coding: utf-8 -*-
"""引用摘录：把整篇知识文档切成可引用的段落，并按正文 claim 选出最相关的一段。

约束：
- 确定性，不调 LLM、不引入新依赖；
- quote 必须是原文精确子串（reference / notice 例外，单独标注）；
- 文档很短（43 篇、平均 461 字），切段和打分都在毫秒级完成。
"""
from __future__ import annotations

import re

MAX_QUOTE = 240
MATCH_MIN = 0.25
QUERY_MIN = 0.12

# 营养素文档的固定小节标签；65 号脚本追加的补充资料也包含在内。
NUTRIENT_LABELS = [
    "名称", "类别", "主要功能", "可能的缺乏表现", "常见食物来源",
    "相互作用与注意事项", "促进吸收或利用",
    "影响吸收、利用或摄入的因素", "摄入不足或缺乏风险较高的人群",
    "参考资料",
]
_LABEL_RE = re.compile(
    r"(?m)^\s*(" + "|".join(re.escape(x) for x in NUTRIENT_LABELS) + r")："
)
_SUPPLEMENT_MARK = "【补充资料：吸收与高风险人群】"

# 主题文档切句：只按中文标点/换行，不按英文 "."（避免切碎 0.6、5%、18-29、URL）。
_SENT_RE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?")
# 正文 claim / 营养素标签块：不按分号切，避免把「月经量较大的女性；孕妇；…」切成碎片。
_LABEL_SENT_RE = re.compile(r"[^。！？!?\n]+[。！？!?]?")
_BODY_SENT_RE = re.compile(r"[^。！？!?\n]+[。！？!?]?")
_CLAUSE_RE = re.compile(r"[^，,；;\n]+[，,；;]?")
_EDGE_SEP = " \t\r\n；;，,、"
_CJK_RUN = re.compile(r"[一-鿿]+")
_ASCII_TOKEN = re.compile(r"[a-zA-Z]+|\d+(?:\.\d+)?")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_CITE_RE = re.compile(r"\[(\d{1,3})\](?!\()")

_NOISE_RE = re.compile(
    r"这些表现并非|不能依据单个症状|是否缺乏需结合|不能自行判断缺乏|"
    r"参考资料：|请以.*原文为准|本节不给数值|不构成医学诊断|不替代.*诊疗|"
    r"不能替代药物|如有不适|及时就医|【补充资料："
)

_ANAPHORA_RE = re.compile(
    r"^(这|那|该|其|此|上述|这条|这种|这类|它|他|她|但|不过|然而|所以|因此)"
)

# 轻量同义扩展：用户说食物/口语，原文用营养素/医学词时补一层桥接，不引入外部词典。
_SYNONYMS = {
    "香蕉": ("钾", "富钾"),
    "肾病": ("肾功能", "肾脏"),
    "补钾": ("富钾", "钾"),
    "浓茶": ("茶", "多酚"),
    "咖啡": ("多酚",),
    "月经": ("经期", "月经量"),
    "怀孕": ("孕妇", "孕期"),
    "备孕": ("孕妇", "孕期"),
    "抽筋": ("痉挛", "肌肉痉挛"),
    "贫血": ("缺铁", "铁"),
}

# 极常见的功能 2-gram，避免虚词把重叠分抬高；领域词（铁/钙/吸收/缺乏等）不在此列。
_COMMON_GRAMS = {
    "的是", "可以", "如果", "每天", "建议", "可能", "以及", "或者", "因为", "所以",
    "这个", "那个", "我们", "你们", "他们", "自己", "没有", "不会", "需要", "进行",
    "一个", "一种", "什么", "怎么", "哪些", "多少", "是否", "不能", "不要", "就是",
    "还是", "而且", "但是", "不过", "另外", "同时", "其中", "对于", "关于", "通过",
    "由于", "因此", "然后", "已经", "正在", "比如", "例如", "一般", "通常", "主要",
    "相关", "作用", "情况", "人群", "食物", "营养", "比较", "这样", "那样", "的话",
    "时候", "一定", "一些", "这些", "那些", "以上", "以下", "比较", "不同",
}

# 小节意图 → claim/query 关键词（用于 locator 加权，不替代文本匹配）。
_CUE_RULES = [
    (("症状", "表现", "乏力", "缺乏", "抽筋", "口角", "贫血"),
     ("可能的缺乏表现", "缺乏表现")),
    (("食物", "来源", "补", "吃", "喝", "奶", "豆", "菜"),
     ("常见食物来源", "食物来源")),
    (("吸收", "同服", "一起", "茶", "咖啡", "抑制", "促进"),
     ("相互作用与注意事项", "促进吸收或利用", "影响吸收、利用或摄入的因素")),
    (("高风险", "孕妇", "老人", "儿童", "月经", "备孕", "怀孕", "哺乳"),
     ("摄入不足或缺乏风险较高的人群", "高危")),
    (("作用", "功能", "为什么", "好处", "有什么用"), ("主要功能",)),
]


def is_noise(text: str) -> bool:
    return bool(_NOISE_RE.search(text or ""))


def _trim_span(content: str, start: int, end: int) -> tuple[int, int]:
    while start < end and content[start] in _EDGE_SEP:
        start += 1
    while end > start and content[end - 1] in _EDGE_SEP:
        end -= 1
    return start, end


def _make_segment(content: str, start: int, end: int, locator: str) -> dict | None:
    start, end = _trim_span(content, start, end)
    if end - start < 8:
        return None
    text = content[start:end]
    if is_noise(text):
        return None
    return {"quote": text, "locator": locator, "start": start, "end": end}


def _split_spans(content: str, start: int, end: int) -> list[tuple[int, int]]:
    """按中文句末/分号/换行切句；超长句再按中文逗号切，保证 quote 不会一整段 800 字。"""
    spans: list[tuple[int, int]] = []
    for match in _SENT_RE.finditer(content, start, end):
        s, e = match.start(), match.end()
        if e - s <= MAX_QUOTE:
            spans.append((s, e))
            continue
        sub = content[s:e]
        for cm in re.finditer(r"[^，,\n]+[，,]?", sub):
            ss, se = s + cm.start(), s + cm.end()
            if se - ss >= 8:
                spans.append((ss, se))
    return spans


def _label_spans(content: str, start: int, end: int) -> list[tuple[int, int]]:
    """标签块内按句号切句；不按分号切，保留「月经量大的女性；孕妇；…」这类完整列表。"""
    spans: list[tuple[int, int]] = []
    for match in _LABEL_SENT_RE.finditer(content, start, end):
        s, e = match.start(), match.end()
        if e - s <= MAX_QUOTE:
            spans.append((s, e))
            continue
        sub = content[s:e]
        for cm in re.finditer(r"[^，,\n]+[，,]?", sub):
            ss, se = s + cm.start(), s + cm.end()
            if se - ss >= 8:
                spans.append((ss, se))
    return spans


def _nutrient_segments(content: str) -> list[dict]:
    hits = list(_LABEL_RE.finditer(content))
    if not hits:
        return []
    segs: list[dict] = []
    supp_pos = content.find(_SUPPLEMENT_MARK)
    first_start = hits[0].start()
    if first_start > 0:
        head = _make_segment(content, 0, first_start, "开头")
        if head:
            segs.append(head)
    for i, hit in enumerate(hits):
        label = hit.group(1)
        if label == "参考资料":
            continue
        block_start = hit.end()
        block_end = hits[i + 1].start() if i + 1 < len(hits) else len(content)
        spans = _label_spans(content, block_start, block_end)
        for j, (s, e) in enumerate(spans):
            locator = label
            if supp_pos >= 0 and hit.start() > supp_pos:
                locator = "补充资料 · " + label
            if len(spans) > 1:
                locator += f" · 第 {j + 1} 句"
            seg = _make_segment(content, s, e, locator)
            if seg:
                segs.append(seg)
    return segs


def _topic_segments(content: str) -> list[dict]:
    spans = _split_spans(content, 0, len(content))
    segs: list[dict] = []
    for i, (s, e) in enumerate(spans):
        text = content[s:e]
        if is_noise(text):
            continue
        seg = _make_segment(content, s, e, f"第 {i + 1} 句")
        if seg:
            segs.append(seg)
        # 指代/过短句补前一句窗口，避免「但富钾是有前提的」丢失条件。
        if i > 0 and (_ANAPHORA_RE.match(text.strip()) or len(text.strip()) < 30):
            ps = spans[i - 1][0]
            window_start = max(ps, e - MAX_QUOTE)
            window = _make_segment(
                content, window_start, e, f"第 {i}–{i + 1} 句（含前句）"
            )
            if window:
                segs.append(window)
    return segs


def split_source_segments(content: str, kind: str = "doc") -> list[dict]:
    """把一条资料切成可引用片段；返回 [{quote, locator, start, end}]。"""
    content = content or ""
    if not content.strip():
        return []
    if kind == "nutrient" or _LABEL_RE.search(content):
        segs = _nutrient_segments(content)
        if segs:
            return segs
    return _topic_segments(content)


def _in_code(text: str, pos: int) -> bool:
    before = text[:pos]
    if before.count("```") % 2 == 1:
        return True
    line_start = before.rfind("\n") + 1
    return before[line_start:].count("`") % 2 == 1


def _body_spans(text: str) -> list[tuple[int, int]]:
    return [
        (m.start(), m.end())
        for m in _BODY_SENT_RE.finditer(text)
        if m.group().strip()
    ]


def _span_at(spans: list[tuple[int, int]], pos: int) -> int | None:
    for i, (s, e) in enumerate(spans):
        if s <= pos < e:
            return i
        if pos < s:
            return None
    return None


def scan_citation_occurrences(text: str, max_n: int) -> list[dict]:
    """扫描正文里的 [n]，返回每条引用的 claim 句子窗口与 occurrence。"""
    text = text or ""
    spans = _body_spans(text)
    counts: dict[int, int] = {}
    out: list[dict] = []
    for match in _CITE_RE.finditer(text):
        n = int(match.group(1))
        if n < 1 or n > max_n or _in_code(text, match.start()):
            continue
        counts[n] = counts.get(n, 0) + 1
        si = _span_at(spans, match.start())
        if si is None:
            cur_start = max(0, match.start() - 120)
            cur_end = min(len(text), match.end() + 120)
            prev_start = prev_end = None
        else:
            cur_start, cur_end = spans[si]
            if si > 0:
                prev_start, prev_end = spans[si - 1]
            else:
                prev_start = prev_end = None
        out.append({
            "n": n,
            "occurrence": counts[n],
            "start": match.start(),
            "end": match.end(),
            "cur_start": cur_start,
            "cur_end": cur_end,
            "prev_start": prev_start,
            "prev_end": prev_end,
        })
    return out


def _clean_markdown(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[(\d+)\](?!\()", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^[#>\-\*\s]+", "", text, flags=re.M)
    text = re.sub(r"[*_~|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def claim_context(text: str, occurrence: dict) -> str:
    """取 citation 所在的分句；同一句里有多处引用时，避免每处都拿整句去匹配。"""
    cur_start, cur_end = occurrence["cur_start"], occurrence["cur_end"]
    sentence = text[cur_start:cur_end]
    rel = occurrence["start"] - cur_start
    clauses = [(m.start(), m.end()) for m in _CLAUSE_RE.finditer(sentence)]
    clause_index = next(
        (i for i, (s, e) in enumerate(clauses) if s <= rel < e), None
    )
    if clause_index is not None:
        s, e = clauses[clause_index]
        if e - s < 12 and clause_index > 0:
            s = clauses[clause_index - 1][0]
        cur = sentence[s:e]
    else:
        cur = sentence
        prev_start = occurrence.get("prev_start")
        if prev_start is not None and (
            _ANAPHORA_RE.match(cur.strip()) or len(cur.strip()) < 12
        ):
            cur = text[prev_start:cur_end]
    return _clean_markdown(cur)[:200]


def claim_candidates(text: str, occurrence: dict) -> list[str]:
    """同时试「所在分句」和「整句」：引用常挂在句末，真正依据可能在前面的分句。"""
    clause = claim_context(text, occurrence)
    sentence = _clean_markdown(
        text[occurrence["cur_start"]:occurrence["cur_end"]]
    )[:200]
    out: list[str] = []
    for candidate in (clause, sentence):
        candidate = candidate.strip()
        if candidate and candidate not in out:
            out.append(candidate)
    return out or [""]


def _expand(text: str) -> str:
    extra: list[str] = []
    for key, values in _SYNONYMS.items():
        if key in text:
            extra.extend(values)
    return text + (" " + " ".join(extra) if extra else "")


def _grams(text: str) -> dict[str, float]:
    text = (text or "").lower()
    out: dict[str, float] = {}
    for run in _CJK_RUN.findall(text):
        for n, weight in ((2, 0.25), (3, 0.6), (4, 1.0)):
            for i in range(len(run) - n + 1):
                gram = run[i:i + n]
                out[gram] = max(out.get(gram, 0.0), 0.1 if gram in _COMMON_GRAMS else weight)
    for token in _ASCII_TOKEN.findall(text):
        out[token] = max(out.get(token, 0.0), 1.2)
    if len(out) > 400:
        out = dict(sorted(out.items(), key=lambda kv: kv[1], reverse=True)[:400])
    return out


def _overlap(a: str, b: str) -> float:
    """加权重叠 / sqrt(claim 权重)，避免长 claim 被大量未命中的 3/4-gram 稀释。"""
    ga, gb = _grams(a), _grams(b)
    total = sum(ga.values()) or 1.0
    return sum(w for g, w in ga.items() if g in gb) / (total ** 0.5)


def _cue_bonus(locator: str, claim: str, query: str) -> float:
    if not locator:
        return 0.0
    bonus = 0.0
    for keys, labels in _CUE_RULES:
        if any(k in claim for k in keys):
            if any(label in locator for label in labels):
                bonus += 0.06
        if query and any(k in query for k in keys):
            if any(label in locator for label in labels):
                bonus += 0.03
    return min(bonus, 0.12)


def score_segment(claim: str, query: str, segment: dict, source: dict) -> float:
    text = segment.get("quote") or ""
    if is_noise(text):
        return -1.0
    claim_expanded = _expand(claim)
    query_expanded = _expand(query) if query else ""
    score = 0.65 * _overlap(claim_expanded, text)
    if query_expanded:
        score += 0.35 * _overlap(query_expanded, text)

    claim_nums = set(_NUM_RE.findall(claim))
    seg_nums = set(_NUM_RE.findall(text))
    hits = len(claim_nums & seg_nums)
    if hits:
        score += min(0.18, 0.06 * hits)

    title = str(source.get("title") or "")
    base = re.sub(r"(营养知识|食养指南|膳食要点)$", "", title).strip()
    if base and base in claim and base in text:
        score += 0.08
    title_grams = _grams(title)
    segment_grams = _grams(text)
    if any(
        len(g) >= 3 and g in title_grams and g in segment_grams
        for g in _grams(claim)
    ):
        score += 0.10

    score += _cue_bonus(segment.get("locator") or "", claim, query)

    length = len(text)
    if length > 180:
        score *= 1.0 / (1.0 + (length - 180) / 300.0)
    return round(score, 6)


def _cap_quote(quote: str, limit: int = MAX_QUOTE) -> str:
    quote = quote or ""
    if len(quote) <= limit:
        return quote
    cut = max(
        quote.rfind("。", 0, limit),
        quote.rfind("；", 0, limit),
        quote.rfind(";", 0, limit),
    )
    return quote[:cut + 1] if cut >= 20 else quote[:limit]


def best_for_query(segments: list[dict], query: str, source: dict) -> dict | None:
    """给流式期间的 sources 一个 query 相关的兜底段。"""
    if not segments or not query:
        return None
    best = None
    best_score = 0.0
    for seg in segments:
        score = score_segment(query, query, seg, source)
        if score > best_score:
            best_score = score
            best = seg
    if best is None or best_score < QUERY_MIN:
        return None
    return {
        "quote": _cap_quote(best.get("quote") or ""),
        "locator": best.get("locator") or "",
        "match": "query",
    }


def refine_sources(
    sources: list[dict], docs: dict, full_text: str, query: str
) -> list[dict]:
    """正文流结束后，按每处 [n] 的 claim 重新选原文摘录。"""
    refined = [dict(src) for src in (sources or [])]
    occurrences = scan_citation_occurrences(full_text or "", len(refined))
    by_source: dict[int, list[dict]] = {}
    for occ in occurrences:
        by_source.setdefault(occ["n"], []).append(occ)

    for src in refined:
        try:
            sid = int(src.get("id"))
        except (TypeError, ValueError):
            sid = src.get("id")
        doc = (docs or {}).get(str(sid)) or {}
        kind = src.get("kind") or "doc"
        quotes: list[dict] = []

        for occ in by_source.get(sid, []):
            k = occ["occurrence"]
            if kind == "reference":
                ref = src.get("reference") or {}
                quote = ref.get("headline") or src.get("snippet") or ""
                age = ref.get("age_group")
                locator = f"成人（{age}岁）" if age else "营养参考值"
                quotes.append({
                    "occurrence": k, "quote": quote,
                    "locator": locator, "match": "reference",
                })
                continue
            if kind == "notice":
                quotes.append({
                    "occurrence": k, "quote": src.get("snippet") or "",
                    "locator": "库内暂无参考值", "match": "notice",
                })
                continue
            if kind == "food":
                # IMP-088：食材成分是结构化摘要，不做 claim 切段；quote 取内部 content 开头，
                # 保证是精确子串且能展示数值（headline 只是其中第一行）。
                food = src.get("food") or {}
                doc_content = doc.get("content") or ""
                quote = doc_content[:MAX_QUOTE] or str(food.get("headline") or "")
                quotes.append({
                    "occurrence": k, "quote": _cap_quote(quote),
                    "locator": "每 100g 可食部", "match": "food",
                })
                continue

            claims = claim_candidates(full_text, occ)
            segments = doc.get("segments") or []
            best = None
            best_score = -1.0
            for claim in claims:
                for seg in segments:
                    score = score_segment(claim, query, seg, src)
                    if score > best_score:
                        best_score = score
                        best = seg

            if best is not None and best_score >= MATCH_MIN:
                quotes.append({
                    "occurrence": k,
                    "quote": _cap_quote(best.get("quote") or ""),
                    "locator": best.get("locator") or "",
                    "match": "claim",
                })
            elif src.get("fallback_quote"):
                fallback = src["fallback_quote"]
                quotes.append({
                    "occurrence": k,
                    "quote": fallback.get("quote") or "",
                    "locator": fallback.get("locator") or "",
                    "match": "query",
                })
            else:
                quotes.append({
                    "occurrence": k,
                    "quote": src.get("snippet") or "",
                    "locator": "资料开头",
                    "match": "snippet",
                })

        src["quotes"] = sorted(quotes, key=lambda q: q["occurrence"])
    return refined
