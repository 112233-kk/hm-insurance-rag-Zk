# =============================================================================
# 文件职责：会话管理的 HTTP 接口层（新建 / 列表 / 改名 / 删除 / 历史消息）。
# 链路位置：前端 AdvisorPage 调用 → 本文件 → ChatThreadService →
#           chat_threads 表 + LangGraph 检查点（历史消息与删除会话时）。
# 对外提供：/api/v1/chat-threads 下的 5 个接口。
# 注意：`x-user-id` 只是演示用的“身份声明”，代码没有校验它是否真的登录过。
# =============================================================================
from typing import Annotated
from fastapi import Response, status

from fastapi import APIRouter, Depends, Header,Response,Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.chat_thread.schemas import *
# 星号导入会把 schemas 里 import 过的 UUID 也带进本文件命名空间，
# 所以下面可以直接用 `UUID` 标注 thread_id。这是“隐式依赖”，可读性一般，但保留原样不改。
from app.modules.chat_thread.service import ChatThreadService

router = APIRouter(prefix="/api/v1/chat-threads", tags=["会话管理的接口"])


def get_service(request:Request,session: AsyncSession = Depends(get_session)):
    # 依赖注入工厂：同时拿到“数据库 Session”和“全局编译好的 Agent”。
    # Agent 之所以从 app.state 取，是因为它只在应用启动时创建一次，所有请求共享。
    # 删除会话时要同时清理 LangGraph 的检查点记录，所以 Service 需要 agent。
    agent = request.app.state.agent
    return ChatThreadService(session,agent)


@router.post("", response_model=ChatThreadResponse)
async def create_chat_thread(
        request: ChatThreadCreate,
        # Header(alias="x-user-id")：从请求头取用户 id；没传会直接 422，不是“可选登录”。
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """创建会话"""

    # 请求体只传 title；user_id 来自请求头，服务端不接受客户端指定“替别人建会话”。
    return await service.add(user_id, request.title)


@router.get("",response_model=list[ChatThreadResponse])
async def list_chat_threads(
        user_id:Annotated[int,Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service)
):
#查询会话
    # 只返回当前 header 用户自己的会话，排序在 Repository 里按 updated_at 倒序。
    return await service.list_by_user(user_id)

@router.patch("/{thread_id}",response_model=ChatThreadResponse)
async def rename(
        # 路径参数类型是 UUID：格式不合法时 FastAPI 自动返回 422，不会进到业务代码。
        thread_id :UUID,
        request:ChatThreadCreate,
        user_id:Annotated[int,Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    #重命名会话
    # 复用 ChatThreadCreate 作为请求体，所以改名时也要求带 title。
    return await service.rename(user_id,thread_id,request.title)


@router.delete("/{thread_id}",status_code=status.HTTP_204_NO_CONTENT,)
async def delete_chat_thread(
        thread_id :UUID,
        user_id:Annotated[int,Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    #删除会话
    # 204 表示“成功但没有响应体”，所以下面显式返回一个空 Response；
    # 不返回 Response 的话，FastAPI 可能尝试序列化 None。
    await service.delete_chat(user_id,thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{thread_id}/messages",response_model=ChatHistoryResponse)
async def get_history_session(
        thread_id :UUID,
        user_id:Annotated[int,Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    # 历史消息不在 chat_threads 表里，而是从 LangGraph 的检查点快照中读出来，
    # Service 会把 LangChain 的消息类型转成简单的 {role, content}。
    seaaions = await service.history_session(user_id,thread_id)
    return ChatHistoryResponse(thread_id=thread_id,messages=seaaions)
