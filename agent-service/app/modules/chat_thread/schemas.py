# =============================================================================
# 文件职责：会话模块的出入参模型（创建请求、会话响应、历史消息响应）。
# 链路位置：router 接收/返回这些模型；前端 api.ts 的 ChatThread / ChatHistory 与之对应。
# 对外提供：ChatThreadCreate、ChatThreadResponse、ChatMessageResponse、ChatHistoryResponse。
# =============================================================================
from datetime import datetime
from uuid import UUID
from typing import Any, Literal
from pydantic import Field, field_validator, BaseModel




class ChatThreadCreate(BaseModel):
    """创建会话请求"""

    # 只给 title 一个默认值，所以前端可以传空对象创建“新会话”；
    # min_length/max_length 会在校验阶段拦截过短或过长的标题。
    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        # 先 strip 再交给 Pydantic 做长度校验（mode="before" 的意义就在这），
        # 否则 "   " 会被当作长度 3 的合法标题。
        return value.strip()

class ChatThreadResponse(BaseModel):
    """会话响应"""

    # created_at / updated_at 由数据库或 ORM 自动维护，前端用 updated_at 排序展示。
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime





class ChatMessageResponse(BaseModel):
    """历史消息"""

    # role 限定只能是这两个值：前端据此决定气泡在左边还是右边。
    role: Literal["user", "assistant"]
    content: str


class ChatHistoryResponse(BaseModel):
    """会话历史响应"""

    # 把 thread_id 回显给前端，便于前端确认“这批历史属于哪个会话”。
    thread_id: UUID
    messages: list[ChatMessageResponse]
