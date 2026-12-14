# =============================================================================
# 文件职责：会话模块的业务异常定义。
# 链路位置：Service 在“会话不存在/不属于当前用户”时抛出 → app/main.py 的异常处理器转成 JSON。
# 对外提供：ChatThreadNotFoundError。
# =============================================================================
from app.common.exception import ApplicationError


class ChatThreadNotFoundError(ApplicationError):
    """会话不存在或不属于当前用户"""
    # 继承基类后只需覆盖三个类属性，就得到一个“自带状态码和错误码”的异常。
    # 用 400 而不是 404：故意不区分“不存在”和“不是你的”，避免泄露别人的会话是否存在。
    status_code = 400
    code = "CHAT_THREAD_NOT_FOUND"
    message = "会话不存在或不属于当前用户"
