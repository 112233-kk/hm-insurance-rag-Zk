# =============================================================================
# 文件职责：对话接口的请求模型。
# 链路位置：前端 POST /api/v1/chat 的 JSON body → FastAPI 校验成 ChatRequest → ChatService。
# 对外提供：ChatRequest。
# =============================================================================
from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """基础对话请求"""

    # thread_id 必须是合法 UUID；格式不对时 FastAPI 直接返回 422。
    # 它是 LangGraph 的“记忆钥匙”：同一个 thread_id 会接上同一段对话历史。
    thread_id: UUID
    # min_length=1 拦掉空字符串，避免把空消息送进大模型（前端也做了 trim 判空，属于双重保险）。
    message: str = Field(min_length=1)
