# =============================================================================
# 文件职责：对话模块的业务层（流式版本）：校验会话归属，把 LangGraph 的事件流
#           翻译成前端约定的 SSE 事件（message / done）。
# 链路位置：router_sse.chat → 本文件 → LangGraph 主图（astream_events）→ 上游模型/工具。
# 对外提供：ChatService.chat()（一个异步生成器，逐条产出 ServerSentEvent）。
# =============================================================================
from fastapi.sse import ServerSentEvent
from langchain_core.messages import HumanMessage,AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger

logger = get_logger(__name__)
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from app.modules.chat_thread.repository import ChatThreadRepository


class ChatService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        # 这里只保留 repository 和 agent：本流程不需要主动 commit（聊天只读业务表；
        # 对话内容由 checkpointer 自己写入），所以没必要把 session 存成字段。
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def chat(
        self,
        user_id: int,
        request: ChatRequest,
    ) -> str:
        # 说明：返回值标注写的是 str，但函数里用了 yield，实际返回的是“异步生成器”；
        # 标注不准确，属于原样保留（不影响运行）。
        # 1.校验会话是否属于当前用户
        # 聊天前必须先验证 thread_id 归属，否则拿到别人的 id 就能续写别人的会话。
        thread = await self.repository.find_chat(
            user_id,
            request.thread_id,

        )
        if thread is None:
            # `raise 异常类` 是合法写法（Python 会自动实例化），最终由 main.py 的异常处理器转成 JSON。
            raise ChatThreadNotFoundError

        # 2.调用Agent
        # 2.1.消息输入
        # LangGraph 的输入约定：messages 列表会被追加到该会话已有的消息后面。
        _input = {"messages": [HumanMessage(content=request.message)]}
        # 2.2.会话ID
        # thread_id 决定读哪份检查点历史；注意必须是字符串，UUID 对象不能直接作为 key。
        config = {"configurable": {"thread_id": str(request.thread_id)}}
        # 2.3.调用
        # astream_events 返回“事件流”：图的每个节点开始/结束、模型每个 token、工具调用
        # 都会产生事件。version="v3" 指定事件格式版本（不同版本字段结构不同）。
        result = await self.agent.astream_events(_input, config, version="v3")


        # # 3.取出最后一条AI消息
        # 下面这段是弃用思路：想等整条 AI 消息生成完再按字符切开发，
        # 但 astream_events 返回的是事件流，没有 .messages 属性，所以改用下方实现。
        # async for message in result.messages:
        #     async for text in message.text:
        #         yield ServerSentEvent(data=text,event="message")
        # yield ServerSentEvent(data="[DONE]",event="done")

        async for event in result:
            method = event['method']
            # 判断事件类型，可以是messages、interrupts等等
            # 只处理 messages 事件（模型输出）；节点生命周期等其他事件直接丢弃。
            if method == 'messages':
                # 事件结构假设：params.data 是一个元组/列表，第 0 个元素是本条消息或片段。
                # 这是 v3 事件格式的约定；若版本变化，这里可能需要调整。
                data = event['params']['data'][0]
                # 情况 A：拿到的是完整的 AIMessage（例如非流式节点或最终消息）。
                if isinstance(data, AIMessage):
                    yield ServerSentEvent(data=data.text, event="message")
                # 情况 B：拿到的是 dict 形式的增量片段（流式 token）。
                # 注意：这里先判断 `.get`，说明代码假定 data 是 dict；
                # 若 data 是字符串等其他类型，会因没有 .get 而报错（原样保留）。
                elif data.get('delta') and data['delta'].get('text'):
                    yield ServerSentEvent(data=data['delta'].get('text'), event="message")
        # 所有事件处理完，发一个结束标记。前端并不解析 done，它靠“流结束”来收尾。
        # 若中途抛异常，生成器会直接中断，客户端收不到这个 done 事件。
        yield ServerSentEvent(data="[DONE]",event="done")
