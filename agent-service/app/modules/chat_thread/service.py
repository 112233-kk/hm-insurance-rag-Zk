# =============================================================================
# 文件职责：会话模块的业务层（事务边界、归属校验、历史消息转换）。
# 链路位置：chat_thread/router → 本文件 → ChatThreadRepository（chat_threads 表）
#           + LangGraph 检查点（删除会话、读取历史消息时）。
# 对外提供：add / list_by_user / rename / delete_chat / history_session。
# =============================================================================
from uuid import UUID

from langchain_core.messages import HumanMessage, AIMessage
from sqlalchemy.ext.asyncio import AsyncSession
from langgraph.graph.state import CompiledStateGraph
from .repository import ChatThreadRepository
from .models import ChatThread
from .schemas import ChatMessageResponse


class ChatThreadService:

    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        # agent 是编译后的主图；本层只用它的 checkpointer 和状态查询能力，
        # 用来实现“删会话时连带删记忆”和“读历史消息”。
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def add(self, user_id: int , title: str):
        # 用上下文管理，开启事务，运行完成，自动commit，出现异常，自动rollback
        # `session.begin()` 会显式开启事务；`async with` 退出时：
        #   - 正常结束 → 自动 commit
        #   - 抛异常   → 自动 rollback
        # 大白话：这一段要么全部成功，要么全部撤销。
        async with self.session.begin():
            # 创建对象，对象 映射 到数据库 一条数据
            # id 由 ORM 的 default=uuid4 在 Python 侧生成；title 由请求体传入。
            chat_thread = ChatThread(user_id = user_id, title = title)
            # 新增对象，就是插入一条数据
            # 这里只是把对象加入 Session 的“待写入队列”，真正 INSERT 发生在 flush/commit 时。
            await self.repository.add(chat_thread)

            # 因为 AsyncSessionFactory 配了 expire_on_commit=False，
            # 所以 commit 之后仍然可以读取这个对象的字段（不会被立刻失效）。
            return chat_thread
    #查询会话列表
    async def list_by_user(self,user_id:int)->list[ChatThread]:
        # 纯只读查询，不需要显式事务包裹（数据库会自动使用当前连接执行 SELECT）。
        return  await self.repository.list_by_user(user_id)


    async  def  rename(self,user_id:int,thread_id :UUID,title:str):
        async with self.session.begin():
            # 先按 (user_id, thread_id) 查，既确认存在，也确认“是你的会话”。
            thread = await self.repository.find_chat( user_id,thread_id)
            if thread is None:
                # 原样保留的已知瑕疵：这里 raise 的是 Repository 类（不是异常类），
                # 运行时会变成 TypeError。按设计应抛 ChatThreadNotFoundError；
                # 本次注释任务只加注释，不改逻辑。
                raise ChatThreadRepository
            #查询后直接修改字段,触发数据库更新
            # ORM 的“脏检查”：给已持久化对象的属性赋值后，flush 时会自动生成 UPDATE。

            thread.title = title
            # flush 把 UPDATE 发给数据库，但事务还没提交；
            # 随后 refresh 重新 SELECT 一次，拿到数据库侧 onupdate 生成的新 updated_at。
            await self.session.flush()
            await self.session.refresh(thread)
        # 退出 async with 时才真正 commit。
        return thread


    #删除会话
    async def delete_chat(self,user_id:int,thread_id :UUID)->None:
        async with self.session.begin():
            thread = await self.repository.find_chat(user_id, thread_id)
            if thread is None:
                # 同上：抛的是 Repository 类，属于已知瑕疵，未改动。
                raise ChatThreadRepository

            # 先删 LangGraph 的记忆：检查点表里的记录用 thread_id 关联。
            # 注意：这一步走的是 checkpointer 自己的连接池，和当前数据库事务不是同一个连接，
            # 所以严格来说“删记忆 + 删会话行”不是跨库原子操作（原样保留）。
            await self.agent.checkpointer.adelete_thread(str(thread_id))
            # 再删业务表里的会话行；两者都成功，事务才会提交。
            await self.repository.delete(thread)


    #查询会话历史
    async def history_session(self,user_id:int,thread_id :UUID)->list[ChatMessageResponse]:

            # 只读操作，没有包事务。
            thread = await self.repository.find_chat( user_id,thread_id)
            if thread is None:
                # 同样是已知瑕疵：抛的是类而不是异常实例（未改动）。
                raise ChatThreadRepository

            # configurable.thread_id 是 LangGraph 约定的“记忆槽位编号”。
            config = {"configurable": {"thread_id": str(thread_id)}}
            # aget_state 读取该会话最新一次检查点快照（不是流式，只取当前状态）。
            snapshot = await self.agent.aget_state(config)
            # values 是图的状态字典；取不到 messages 时用 [] 兜底。
            ms = snapshot.values.get("messages",[])
            messages = []
            for message in ms:
                # 只把“用户说的”和“助手说的”转给前端；
                # 注意这里没有跳过带 tool_calls 的 AIMessage，若其 text 为空，
                # 前端可能会收到一条空内容助手消息（现状如此，未改动）。
                if isinstance(message,HumanMessage):
                    messages_response = ChatMessageResponse(
                        role="user",
                        content=message.text
                    )
                    messages.append(messages_response)
                if isinstance(message,AIMessage):
                    messages_response = ChatMessageResponse(
                        # `.text` 会自动从 content（字符串或分块列表）中抽取出纯文本。
                        role="assistant",
                        content=message.text
                    )
                    messages.append(messages_response)

            return messages


