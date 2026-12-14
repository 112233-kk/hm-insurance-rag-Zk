# =============================================================================
# 文件职责：agent-service 的启动入口（FastAPI 应用装配车间）
# 链路位置：所有 HTTP 请求的第一站。它负责把路由、日志、异常处理、CORS、
#           数据库/检查点/智能体等“零件”组装成一个可运行的应用。
# 对外提供：变量 `app`（uvicorn 加载的对象），以及应用启动/关闭时的资源管理。
# =============================================================================
import sys

from app.agents.insurance_advisor import init_insurance_agent
from app.infra.checkpointer import (
    close_checkpointer,
    init_checkpointer,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.agents.orchestrator import init_insurance_orchestrator
from app.common.exception import ApplicationError
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
import uvicorn
from app.modules.product.router import router as product_router
from app.modules.chat_thread.router import router as chat_thread_router
# 旧版“非流式”聊天路由，保留但未启用；当前启用的下一行 SSE 路由
# from app.modules.chat.router import router as chat_router
from app.modules.chat.router_sse import router as chat_router
# 初始化日志系统
# 注意：这一行是在“模块导入时”立即执行的（不在函数里），
# 所以只要有人 import app.main，日志格式就已经配置好，后面的 logger 才能正常工作。
configure_logging(settings.logging.level)
logger = get_logger(__name__)
from contextlib import asynccontextmanager

# 生命周期管理（预留）
# `@asynccontextmanager` 把下面的函数变成一个“异步上下文管理器”：
# FastAPI 会在应用启动时执行 yield 之前的代码，在应用关闭时执行 yield 之后的代码。
# 大白话：yield 就是“开业前准备 / 打烊后打扫”的分界线。
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"【{settings.app.name}】应用启动中...")
    # 这里把 import 放在函数内部，是为了延迟到“启动时”才加载数据库与 RAG 模块，
    # 避免模块导入阶段就因为外部服务不可用而直接崩掉（也让启动失败的信息更集中）。
    from app.infra.database import check_database, close_database
    from app.rag import close_rag
    try:
        # 1.先做一次“SELECT 1”，确认数据库真的能连上，否则启动直接失败（快速暴露问题）
        await check_database()
        # 2.初始化 LangGraph 的检查点保存器（对话记忆要靠它写进 Postgres）
        checkpointer=await init_checkpointer()
        # 3.初始化保险顾问Agent

        # 编译好的主图挂到 app.state 上：整个进程只编译一次，所有请求共用。
        # app.state 是 FastAPI 提供的“应用级储物柜”，请求里可以用 request.app.state 取到。
        app.state.agent =  await init_insurance_orchestrator(checkpointer)
        # yield 之前的代码全部成功，应用才算真正开始对外服务
        yield
    finally:
        # 不管启动是否成功、是否发生异常，关闭阶段都会执行这些清理动作，
        # 避免连接池泄漏（连接池不关，数据库那边会一直占着连接）。
        close_rag()
        await close_checkpointer()
        logger.info("应用关闭中... ")
        await close_database()
# 创建 FastAPI 应用对象。title 会显示在 /docs 页面顶部，debug 控制调试行为。
app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)
# 注册三组路由。FastAPI 会把 router 里声明的路径拼到应用上，
# 所以最终的接口地址形如 /api/v1/products、/api/v1/chat-threads、/api/v1/chat。
app.include_router(product_router)
app.include_router(chat_thread_router)

app.include_router(chat_router)
# CORS配置，解决跨域问题
# 为什么只写两个地址而不是 "*"？因为下面 allow_credentials=True（允许携带凭据），
# 浏览器规范禁止“通配符 + 凭据”同时使用，所以必须明确列出允许的来源。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health", summary="健康检测接口")
async def health_check() -> dict[str, str]:
    # 只返回 ok，不查数据库：这是“存活探针”，用来确认进程还在，不等同于依赖都健康。
    logger.info("执行健康检查")
    return {"status": "ok"}
@app.exception_handler(ApplicationError)
# 统一异常出口：只要业务代码抛出 ApplicationError 及其子类，都会走到这里，
# 转成统一的 JSON 结构，前端就不必为每种错误单独写处理逻辑。
async def handle_application_error(
    request: Request,
    exc: ApplicationError, # 捕获到的异常（这里用自定义异常基类捕获，所有业务异常都会匹配到）
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code, # 异常中自带status
        content={
            "code": exc.code,        # 异常中自带code
            "message": exc.message,  # 异常中自带message
        },
    )

if __name__ == "__main__":
    # 只有“直接运行本文件”（python -m app.main）时才会走这里；
    # 用 uvicorn 命令启动时不会执行这段。
    uvicorn.run(
        # 用“导入字符串”而不是 app 对象，配合 reload 时能重新导入模块；
        # 这里 reload=False，但仍然沿用这种写法。
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        # Windows 默认的事件循环对某些异步库不友好，所以显式切成 SelectorEventLoop；
        # 其他系统交给 uvicorn 自动选择（"auto"）。
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
