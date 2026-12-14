# =============================================================================
# 文件职责：旧版“非流式”对话入口（当前整文件被注释，不参与运行）。
# 链路位置：历史版本中前端 POST /api/v1/chat，等 Agent 全部算完后一次性返回完整文本。
# 对外提供：无（全部语句都在注释里）。保留它是为了对比“一次性返回 vs 流式返回”的差异。
# 说明：本文件没有可执行代码，因此只加了文件头说明，未改动任何原有注释内容。
# =============================================================================
# from typing import Annotated
#
# from sqlalchemy.ext.asyncio import AsyncSession
#
# from fastapi import APIRouter, Depends, Request, Header
# from app.infra.database import get_session
# from .schemas import ChatRequest
# from .service import ChatService
#
# router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])
#
#
# def get_chat_service(
#     request: Request,
#     session: AsyncSession = Depends(get_session)
# ):
#     # 1.创建ChatService
#     agent = request.app.state.agent
#     return ChatService(session, agent)
#
# @router.post("")
# async def chat(
#     request: ChatRequest,
#     user_id: Annotated[int, Header(alias="x-user-id")],
#     service: ChatService=Depends(get_chat_service)
# ):
#     # 1.调用
#     # 旧版这里用 await：必须等整张图跑完才拿到结果，用户会盯着空白等待。
#     response = await service.chat(user_id, request)
#     # 2.返回
#     return response
