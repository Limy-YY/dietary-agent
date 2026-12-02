"""真实账号认证：注册 / 登录 / 游客体验 / 当前用户 / 登出。

身份仍以 JWT 的 `sub` 为唯一标识；`app.user_account` 只负责保存凭据。
业务数据（profile / meal_plan / conversation）继续以 user_id 归属，
因此注册只创建账号行，档案仍由首次 `PUT /api/profile` 建档。

安全口径：
- 登录失败统一返回 1006「用户名或密码错误」，不暴露账号是否存在；
- 密码用 stdlib scrypt 哈希（见 app/core/password.py）；
- 游客账号 is_guest=true、无密码，只能通过 token 使用，不能密码登录。
"""
from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import BizCode, BizError
from app.core.password import hash_password, verify_password
from app.core.response import ApiResponse, api_success
from app.core.security import CurrentUser, create_access_token
from app.db import get_db
from app.schemas.auth import AuthUser, LoginRequest, RegisterRequest

router = APIRouter(prefix="/auth", tags=["auth"])

_ACCOUNT_COLUMNS = "user_id, username, nickname, is_guest, is_active"


def _account_dict(row) -> dict:
    return AuthUser(
        user_id=str(row["user_id"]),
        username=str(row["username"]),
        nickname=row["nickname"],
        is_guest=bool(row["is_guest"]),
    ).model_dump()


def _get_account_by_username(db: Session, username: str):
    return db.execute(
        text(
            f"SELECT {_ACCOUNT_COLUMNS}, password_hash FROM app.user_account "
            "WHERE lower(username) = lower(:username)"
        ),
        {"username": username},
    ).mappings().first()


def _get_account_by_id(db: Session, user_id: str):
    return db.execute(
        text(f"SELECT {_ACCOUNT_COLUMNS} FROM app.user_account WHERE user_id = :uid"),
        {"uid": user_id},
    ).mappings().first()


def _create_account(
    db: Session,
    *,
    user_id: str,
    username: str,
    password_hash: str | None,
    nickname: str | None,
    is_guest: bool,
) -> None:
    try:
        db.execute(
            text(
                "INSERT INTO app.user_account "
                "(user_id, username, password_hash, nickname, is_guest) "
                "VALUES (:uid, :username, :password_hash, :nickname, :is_guest)"
            ),
            {
                "uid": user_id,
                "username": username,
                "password_hash": password_hash,
                "nickname": nickname,
                "is_guest": is_guest,
            },
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        # 唯一索引 user_account_username_lower_uq 命中
        raise BizError(BizCode.USER_EXISTS, "用户名已被占用", http_status=400) from None


def _touch_login(db: Session, user_id: str) -> None:
    db.execute(
        text(
            "UPDATE app.user_account SET last_login_at = now(), updated_at = now() "
            "WHERE user_id = :uid"
        ),
        {"uid": user_id},
    )
    db.commit()


def _auth_result(row, expires_minutes: int | None = None) -> dict:
    user = _account_dict(row)
    return {
        "token": create_access_token(user["user_id"], expires_minutes),
        "user": user,
    }


@router.post("/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> ApiResponse[dict]:
    """注册并直接登录。用户名不区分大小写唯一。"""
    username = payload.username.strip()
    user_id = uuid4().hex
    nickname = (payload.nickname or "").strip() or username
    _create_account(
        db,
        user_id=user_id,
        username=username,
        password_hash=hash_password(payload.password),
        nickname=nickname,
        is_guest=False,
    )
    row = _get_account_by_id(db, user_id)
    return api_success(_auth_result(row))


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> ApiResponse[dict]:
    """用户名 + 密码登录；游客账号（无密码）不能从这里登录。"""
    settings = get_settings()
    row = _get_account_by_username(db, payload.username.strip())
    # 未知用户与错误密码给同一提示，避免账号枚举
    if row is None or not row["password_hash"] or not verify_password(
        payload.password, row["password_hash"]
    ):
        raise BizError(BizCode.BAD_CREDENTIALS, "用户名或密码错误", http_status=400)
    if not row["is_active"]:
        raise BizError(BizCode.ACCOUNT_DISABLED, "账号已被禁用", http_status=403)
    _touch_login(db, row["user_id"])
    expires = (
        settings.REMEMBER_TOKEN_EXPIRE_MINUTES
        if payload.remember
        else settings.TOKEN_EXPIRE_MINUTES
    )
    return api_success(_auth_result(row, expires))


@router.post("/guest")
def guest(db: Session = Depends(get_db)) -> ApiResponse[dict]:
    """游客体验：创建临时访客账号（无密码），仅靠 token 使用。"""
    settings = get_settings()
    if not settings.GUEST_LOGIN_ENABLED:
        raise BizError(BizCode.NOT_FOUND, "游客体验未开启", http_status=404)
    user_id = uuid4().hex
    _create_account(
        db,
        user_id=user_id,
        username=f"guest_{uuid4().hex[:12]}",
        password_hash=None,
        nickname="游客",
        is_guest=True,
    )
    row = _get_account_by_id(db, user_id)
    return api_success(_auth_result(row))


@router.get("/me")
def me(user_id: str = CurrentUser, db: Session = Depends(get_db)) -> ApiResponse[dict]:
    """当前账号信息。旧匿名 token / 已删账号按 401 处理，让前端回登录页。"""
    row = _get_account_by_id(db, user_id)
    if row is None:
        raise BizError(BizCode.UNAUTHORIZED, "账号不存在或已失效", http_status=401)
    if not row["is_active"]:
        raise BizError(BizCode.ACCOUNT_DISABLED, "账号已被禁用", http_status=403)
    return api_success(_account_dict(row))


@router.post("/logout")
def logout() -> ApiResponse[None]:
    """无状态登出：服务端不维护 token 黑名单，真正的登出是前端清除 token。"""
    return api_success(None)
