# =============================================================================
# 文件职责：统一日志配置（structlog + 标准 logging）。
# 链路位置：在 app/main.py 导入阶段最先被调用，之后所有模块用 get_logger() 打日志。
# 对外提供：configure_logging(level)、get_logger(name)、内部辅助 _log_level(level)。
# =============================================================================
from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def configure_logging(level: str = "INFO") -> None:
    """配置彩色控制台日志。"""

    # 把 "info" / "ERROR" 这类字符串转成 logging 模块认识的数字常量。
    log_level = _log_level(level)

    # 配置 Python 标准 logging
    # 第三方库（uvicorn、sqlalchemy）也走标准 logging，所以先把它配置好，
    # structlog 再把日志转发给标准 logging，二者输出风格才能统一。
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    # 清掉已有 handler，避免重复调用时出现“每条日志打印两遍”。
    root_logger.handlers.clear()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(
        logging.Formatter("%(message)s")
    )

    root_logger.addHandler(console_handler)

    # 配置 structlog
    # processors 是“加工流水线”：一条日志依次经过这些函数，最后才被打印。
    processors: list[Any] = [
        # 合并 request_id、conversation_id 等上下文变量
        # 大白话：把一次请求里各层设置的“标签”自动带进每条日志，方便串起整条链路。
        structlog.contextvars.merge_contextvars,
        # 添加 Logger 名称
        structlog.stdlib.add_logger_name,
        # 添加日志级别
        structlog.stdlib.add_log_level,
        # 添加时间
        structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S", utc=False),
        # 允许添加占位符参数
        # 例如 logger.info("用户 %s 登录", name)，这里负责把参数填进占位符。
        structlog.stdlib.PositionalArgumentsFormatter(),
        # 渲染 stack_info=True
        structlog.processors.StackInfoRenderer(),
        # 渲染异常堆栈
        structlog.processors.format_exc_info,
        # 彩色控制台渲染
        # 开发环境可读性优先；生产若想输出 JSON，可换成 JSONRenderer（此处保持原样）。
        structlog.dev.ConsoleRenderer(colors=True),
    ]

    structlog.configure(
        processors=processors,
        # wrapper_class 决定 logger 对象的类型（BoundLogger 支持 .info(...) 绑定字段）。
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        # 第一次使用时缓存 logger 对象，减少重复创建开销。
        cache_logger_on_first_use=True,
    )

    # 控制第三方库日志数量
    # SQLAlchemy 默认很吵：只有我们自己是 DEBUG 时才放开 INFO，否则压到 WARNING。
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO
        if log_level == logging.DEBUG
        else logging.WARNING
    )

    # httpx/httpcore 是底层 HTTP 客户端，正常运行时不需要每条请求都打日志。
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """获取 structlog 日志器。"""
    # name 一般传 __name__，这样日志里能看出是哪一模块打的。
    return structlog.get_logger(name)

def _log_level(level: str) -> int:
    """将字符串日志级别转换为 logging 常量。"""
    # getattr 取不到时回退 INFO：配置写错（如 "INFOO"）不会让应用崩溃，只会退回默认级别。
    # strip().upper() 容忍 " info " 这种带空格、大小写不一致的写法。
    return getattr(logging, level.strip().upper(), logging.INFO)
