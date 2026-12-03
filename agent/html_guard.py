"""P2：Agent 正文 HTML 护栏。

模型仍可能无视提示词输出 <small> / <script> 等 HTML。这里在流式输出前剥离标签并记录日志，
保证前端看到和落库的正文都不含标签；旧数据里的 <small> 由前端白名单兼容，新输出一律剥离。
"""
import logging
import re

logger = logging.getLogger(__name__)

# 保守匹配：<tag> / </tag> / <tag attr="...">；不匹配 "a < b" 这类比较式
_TAG_FULL = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s[^<>]*)?>")


def _looks_like_tag_prefix(text: str) -> bool:
    """text 从 '<' 开始，判断是否可能是尚未闭合的 HTML 标签。"""
    if not text.startswith("<"):
        return False
    rest = text[1:]
    if not rest:
        return True
    if rest.startswith("/"):
        return True
    return rest[0].isalpha()


def strip_html_tags(text: str) -> str:
    """非流式：剥离完整 HTML 标签，保留标签内文字。"""
    if not text:
        return text
    tags = _TAG_FULL.findall(text)
    cleaned = _TAG_FULL.sub("", text)
    if tags:
        logger.warning("Agent 正文包含 HTML 标签，已剥离 %d 处：%r", len(tags), tags[0][:80])
    return cleaned


def _drain(buf: str) -> tuple[str, str]:
    """处理 buf，返回 (可安全输出, 需要继续等待的尾部)。"""
    out: list[str] = []
    i = 0
    while True:
        lt = buf.find("<", i)
        if lt < 0:
            out.append(buf[i:])
            return "".join(out), ""
        out.append(buf[i:lt])
        rest = buf[lt:]

        match = _TAG_FULL.match(rest)
        if match:
            logger.warning("Agent 正文包含 HTML 标签，已剥离：%r", match.group(0)[:80])
            i = lt + match.end()
            continue

        # 有 '>' 但不构成合法标签：当作普通文本输出 '<'
        if ">" in rest:
            out.append("<")
            i = lt + 1
            continue

        # 没有 '>'：可能是跨 token 的标签前缀，先留住
        if _looks_like_tag_prefix(rest):
            return "".join(out), rest

        out.append("<")
        i = lt + 1


def strip_html_stream(chunks):
    """流式剥离 HTML 标签；跨 token 的标签会等完整后再处理。

    末尾仍未闭合的片段原样输出，避免把 "a <b" 这类正常文本误删。
    """
    buf = ""
    for chunk in chunks:
        if not chunk:
            continue
        buf += str(chunk)
        safe, buf = _drain(buf)
        if safe:
            yield safe
    if buf:
        yield buf
