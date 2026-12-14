# =============================================================================
# 文件职责：旧版“非流式”对话业务层（当前整文件被注释，不参与运行）。
# 链路位置：历史版本中 router → 本文件 → agent.ainvoke(...) 一次性返回完整回答。
# 对外提供：无（全部语句都在注释里）。保留用于对比“一次返回”和“流式返回”。
# 说明：本文件没有可执行代码，因此只加了文件头说明，未改动任何原有注释内容。
# =============================================================================
# from langchain_core.messages import HumanMessage
# from langgraph.graph.state import CompiledStateGraph
# from sqlalchemy.ext.asyncio import AsyncSession
#
# from app.modules.chat.schemas import ChatRequest
# from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
# from app.modules.chat_thread.repository import ChatThreadRepository
#
#
# class ChatService:
#     def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
#         self.repository = ChatThreadRepository(session)
#         self.agent = agent
#
#     async def chat(
#         self,
#         user_id: int,
#         request: ChatRequest,
#     ) -> str:
#         # 1.校验会话是否属于当前用户
#         thread = await self.repository.find_chat(
#             user_id,
#             request.thread_id,
#
#         )
#         if thread is None:
#             raise ChatThreadNotFoundError
#
#         # 2.调用Agent
#         # 2.1.消息输入
#         _input = {"messages": [HumanMessage(content=request.message)]}
#         # 2.2.会话ID
#         config = {"configurable": {"thread_id": str(request.thread_id)}}
#         # 2.3.调用
#         # ainvoke 会等整张图执行完，拿到的是最终状态字典（不是流）。
#         result = await self.agent.ainvoke(_input, config)
#
#         # 3.取出最后一条AI消息
#         ai_message = result["messages"][-1]
#         return ai_message.content
