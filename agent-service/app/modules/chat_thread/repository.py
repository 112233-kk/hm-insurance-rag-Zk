# =============================================================================
# 文件职责：会话模块的数据访问层（只管 chat_threads 表的增删查）。
# 链路位置：ChatThreadService → 本文件 → PostgreSQL chat_threads 表。
# 对外提供：add / list_by_user / find_chat / delete。
# =============================================================================
from unittest import result
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ChatThread


class ChatThreadRepository:

    def __init__(self, session:AsyncSession):
        self.session = session

    async def add(self, chat_thread: ChatThread):
        # session.add 只是“登记待插入”，不立即执行 SQL；
        # 真正的 INSERT 在 flush/commit 时发生（事务由 Service 控制）。
        self.session.add(chat_thread)


    #查询当前用户的会话列表
    async def list_by_user(self,user_id:int)->list[ChatThread]:
        result =  await self.session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(
                # 最近聊过的排最前；updated_at 相同时再用 created_at 兜底，保证顺序稳定。
                ChatThread.updated_at.desc(),
                ChatThread.created_at.desc(),
            )
        )

        # scalars(...) 返回的是结果集，all() 才真正取出列表。
        return list(result.all())


    #寻找该会话是否在数据库中,是否属于该用户
    async def find_chat(self,user_id:int, thread_id :UUID)->ChatThread|None:
        # 两个条件必须同时满足：id 匹配，且 user_id 匹配。
        # 这就是“归属校验”的核心：别人的 thread_id 即使被猜到，也查不出来。
        result = await self.session.scalar(
            select(ChatThread).where(
                ChatThread.id == thread_id,
                ChatThread.user_id == user_id
            )
        )
        return result

    #删除指定会话
    async def delete(self,thread :ChatThread)->None:
        # 标记为待删除；DELETE 语句在 flush/commit 时执行。
        await self.session.delete(thread)
