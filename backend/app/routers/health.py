"""健康检查：验证服务与数据库连通性，并暴露知识库向量灌库状态。"""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def health(db: Session = Depends(get_db)) -> dict:
    """GET /api/health：服务与数据库状态。

    `knowledge` 反映知识库向量灌库进度：`with_emb == total_docs` 且 `backlog == 0`
    表示向量齐全；否则混合检索会静默退化成关键词（见 database/64_知识库向量灌库_使用说明.md）。
    14_RAG向量化 未执行时该字段为 null，不影响 service/database 判断。
    """
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    knowledge = None
    if db_status == "ok":
        try:
            row = db.execute(
                text(
                    "SELECT count(*) FILTER (WHERE embedding IS NOT NULL) AS with_emb, "
                    "       count(*) AS total_docs "
                    "FROM knowledge.knowledge_doc WHERE NOT is_deleted"
                )
            ).mappings().one()
            backlog = db.execute(
                text("SELECT count(*) FROM knowledge.v_embedding_backlog")
            ).scalar()
            knowledge = {
                "total_docs": int(row["total_docs"]),
                "with_emb": int(row["with_emb"]),
                "backlog": int(backlog or 0),
            }
        except Exception:  # noqa: BLE001 —— 14 脚本未跑等，只降级 knowledge，不影响连通性判断
            db.rollback()
            knowledge = None

    return {
        "service": "diet-agent-backend",
        "status": "ok" if db_status == "ok" else "degraded",
        "database": db_status,
        "knowledge": knowledge,
    }
