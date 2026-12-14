# =============================================================================
# 文件职责：chat_threads 表的 ORM 模型。
# 链路位置：ChatThreadRepository 读写它；它只存“会话壳子”（标题、归属、时间），
#           真正的聊天正文存在 LangGraph 检查点表里。
# 对外提供：ChatThread（表名 chat_threads）。
# =============================================================================
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ChatThread(Base, CreateAtMixin, UpdateAtMixin):
    """客服会话"""

    __tablename__ = "chat_threads"

    # PG_UUID(as_uuid=True)：数据库里是 uuid 类型，Python 侧拿到的是 uuid.UUID 对象。
    # 这里用别名 PG_UUID，是为了避免和 Python 的 UUID 类型名混淆。
    # default=uuid4：在 Python 侧生成 id，所以对象还没入库就已经有 id，
    # 可以立刻作为 LangGraph 的 thread_id 使用。
    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    # user_id 来自请求头 x-user-id；没有外键约束，也没有真实登录体系（演示项目）。
    user_id: Mapped[int] = mapped_column(BigInteger)
    # 同样双写 default / server_default：ORM 插入和原生 SQL 插入都能得到默认标题。
    title: Mapped[str] = mapped_column(
        String(200),
        default="新会话",
        server_default="新会话",
    )


