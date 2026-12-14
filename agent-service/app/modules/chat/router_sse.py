# =============================================================================
# 文件职责：对话接口的“流式版本”入口（SSE）。
# 链路位置：前端 POST /api/v1/chat → 本文件 → ChatService.chat() → LangGraph 事件流 →
#           原样 yield 给 EventSourceResponse → 浏览器逐段接收。
# 对外提供：POST /api/v1/chat（返回 text/event-stream）。
# =============================================================================
from typing import Annotated
# fastapi.sse 是 FastAPI 较新版本内置的 SSE 支持（本项目实际安装 0.141.x）。
# EventSourceResponse 负责把“事件对象”按 SSE 协议写成响应流。
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, Request, Header
from app.infra.database import get_session
from app.modules.chat.schemas import ChatRequest
# 下面是被注释掉的“非流式”Service；当前使用第二行的流式实现。
# from .service import ChatService
from app.modules.chat.service_sse import ChatService

router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])


def get_chat_service(
    request: Request,
    session: AsyncSession = Depends(get_session)
):
    # 1.创建ChatService
    # agent 是启动时编译好的主图，放在 app.state 里全局复用（编译成本高，不该每请求重建）。
    agent = request.app.state.agent
    return ChatService(session, agent)

# response_class=EventSourceResponse：告诉 FastAPI 这个接口返回的是事件流，而不是普通 JSON。
# 这也让 /docs 里正确标注响应类型。
@router.post("",response_class=EventSourceResponse)
async def chat(
    request: ChatRequest,
    # 必填请求头；没有真实登录体系，这里只是“声明当前用户 id”。
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatService=Depends(get_chat_service)
):
    # 1.调用
    # 注意：service.chat 是 async generator（异步生成器），调用它并不会立刻执行，
    # 而是返回一个“可以逐步取结果”的对象；真正的执行发生在下面的 async for。
    response =  service.chat(user_id, request)
    # 2.返回
    # 端点本身也是 async generator：每拿到一个 ServerSentEvent 就 yield 一次，
    # FastAPI 会立刻把它写给客户端，这就是“流式”的关键。
    async for event in response:
        yield event
