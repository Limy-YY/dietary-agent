"""账号认证请求/响应模型。"""
from pydantic import BaseModel, ConfigDict, Field, field_validator

_USERNAME_PATTERN = r"^[A-Za-z0-9_]{3,32}$"


class RegisterRequest(BaseModel):
    """注册：用户名 + 密码，昵称可选。"""

    model_config = ConfigDict(extra="ignore")

    username: str = Field(min_length=3, max_length=32, pattern=_USERNAME_PATTERN)
    password: str = Field(min_length=8, max_length=64)
    nickname: str | None = Field(default=None, max_length=20)

    @field_validator("username")
    @classmethod
    def _reserve_guest_prefix(cls, value: str) -> str:
        # guest_ 前缀保留给「游客体验」生成的临时账号，避免命名空间冲突
        if value.lower().startswith("guest_"):
            raise ValueError("用户名不能以 guest_ 开头")
        return value


class LoginRequest(BaseModel):
    """登录：用户名 + 密码；remember=true 时签发更长有效期 token。"""

    model_config = ConfigDict(extra="ignore")

    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=64)
    remember: bool = False


class AuthUser(BaseModel):
    """账号公开信息（绝不包含 password_hash）。"""

    user_id: str
    username: str
    nickname: str | None = None
    is_guest: bool = False


class AuthResult(BaseModel):
    token: str
    user: AuthUser
