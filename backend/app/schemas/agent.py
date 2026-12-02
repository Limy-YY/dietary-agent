"""知识检索（T9/T10 / API-15/16）请求与响应模型。"""
from pydantic import BaseModel, Field


class RagQueryRequest(BaseModel):
    query: str = Field(..., description="查询语句")
    top_k: int = Field(5, ge=1, le=20, description="返回片段数，默认 5")


class RagItem(BaseModel):
    doc_id: str | None = None
    title: str
    content: str
    source: str | None = None
    source_id: str | None = None
    source_url: str | None = None
    category: str | None = None
    score: float | None = None
    # IMP-089：仅向量命中的条目带回余弦相似度，供门槛/排查使用；关键词兜底时为 None。
    vector_similarity: float | None = None
    kind: str = "doc"  # doc | nutrient | reference | notice | food（food=食材每100g可食部成分）
    # B7：营养参考值召回路专用。命中营养素时把 RNI/AI（含年龄分层）结构化带回，
    # 便于 Agent 直接引用数值，不必再解析 content 文本。
    reference: dict | None = None
    # IMP-088：食材成分召回路专用。仅 kind=food 使用，携带每 100g 可食部数值与 data_quality，
    # 便于 Agent/前端直接引用，不必再解析 content 文本。
    food: dict | None = None


class RagResult(BaseModel):
    items: list[RagItem]
    # 实际走的检索路径：
    # hybrid_rrf | rrf_text_only | keyword_fallback | reference_only | food_only |
    # food_reference_only | no_hit | func_missing
    # IMP-089 后 no_hit 表示「门槛后没有可靠结果」，items 为空；keyword_fallback 表示混合检索未命中、
    # 但关键词兜底有通过门槛的条目；reference_only 表示文档路为空、仅命中营养素参考值/提示；
    # IMP-088 的 food_only / food_reference_only 表示文档路为空、仅命中食材成分（可带参考值）。
    method: str = "no_hit"
    # 排查用：has_query_vector（是否算得出查询向量）、with_emb / total_docs（库内已灌向量数）
    diag: dict | None = None


class ReverseNutritionRequest(BaseModel):
    symptoms: str = Field(..., description="症状描述，如：口角炎、夜间视力下降")
    top_k: int = Field(5, ge=1, le=20)


class ReverseNutritionResult(BaseModel):
    items: list[RagItem]
    method: str = "keyword_fallback"
    note: str
