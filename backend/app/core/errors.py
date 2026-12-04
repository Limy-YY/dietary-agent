"""业务错误码：与《后端接口契约 v1.2》§2.5 一致。"""
from enum import IntEnum


class BizCode(IntEnum):
    OK = 0
    PARAM_ERROR = 1001
    UNAUTHORIZED = 1002
    FORBIDDEN = 1003
    NOT_FOUND = 1004
    # 真实账号体系（10xx 参数与权限类）
    USER_EXISTS = 1005
    BAD_CREDENTIALS = 1006
    ACCOUNT_DISABLED = 1007
    CALC_FAILED = 2001
    AGENT_CALL_FAILED = 2002
    STRUCTURED_OUTPUT_INVALID = 2003
    DATA_SOURCE_UNAVAILABLE = 2004
    PLAN_STATE_CONFLICT = 2005
    PLAN_GENERATION_FAILED = 2006
    CONTENT_SAFETY_BLOCKED = 3001


class BizError(Exception):
    """业务异常：携带业务码与提示信息。"""

    def __init__(self, code: BizCode, message: str, http_status: int = 400, data=None):
        self.code = code
        self.message = message
        self.http_status = http_status
        #: 可选的机器可读诊断（如替换失败原因/候选），供 Agent 如实解释，不参与展示文案。
        self.data = data
        super().__init__(message)
