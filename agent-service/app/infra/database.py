# =============================================================================
# 文件职责：创建异步数据库引擎、Session 工厂，并提供会话依赖注入与连接健康检查。
# 链路位置：router 通过 get_session 拿到 Session → service/repository 用它执行 SQL；
#           应用启动时 check_database() 做一次连通性探测。
# 对外提供：engine、AsyncSessionFactory、get_session()、close_database()、check_database()。
# =============================================================================
from collections.abc import AsyncGenerator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.logging import get_logger
logger = get_logger(__name__)

# 1. 数据库连接地址
# 这两个判断属于“启动即失败”的快速校验：配置缺失时宁可启动失败，也不要等到第一个请求才报错。
if not settings.db or not settings.db.url:
    raise RuntimeError("db.url未配置，初始化数据库失败！")
DATABASE_URL = settings.db.url

# 2. 创建异步数据库引擎
# 引擎 = 连接池 + 方言（dialect）。真正执行 SQL 时，会从池里借一个连接，用完再还回去。
engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    echo=settings.db.echo,                  # 是否打印SQL语句
    pool_size=settings.db.pool_size,        # 连接池中长期保留的连接数
    max_overflow=settings.db.max_overflow,  # 连接池满后，允许临时创建的额外连接数
    pool_timeout=settings.db.pool_timeout,  # 获取连接的最长等待时间，单位：秒
    pool_recycle=settings.db.pool_recycle,  # 连接存活超过该时间后，在下次取出时重新创建
    pool_pre_ping=True,                     # 从连接池取出连接时，先检查连接是否有效
)

# 3. 创建异步 Session 工厂
# Session 是“一次数据库工作单元”：查询、修改、事务提交都通过它完成。
AsyncSessionFactory = async_sessionmaker(
    bind=engine,
    autoflush=False,        # 执行查询前不自动 flush
    expire_on_commit=False, # commit 后保留 ORM 对象中的属性值
)

# 4. 获取session的工具
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """ 为每个 FastAPI 请求创建独立的 AsyncSession，适用于依赖注入。"""
    # `async with` 保证请求结束后自动关闭 Session（即使中途抛异常也会关闭）。
    # FastAPI 的依赖注入会在 yield 之前把 session 交给路由，请求结束再回到这里收尾。
    async with AsyncSessionFactory() as session:
        yield session

# 5. 释放数据库连接池
async def close_database() -> None:
    """ 关闭数据库引擎并释放连接池中的连接。应在应用关闭时调用。"""
    # dispose 会把池里的连接全部关掉；不调用的话，进程退出前数据库侧可能仍占着连接。
    await engine.dispose()
    logger.info("数据库连接池已关闭~")

# 6. 数据库健康检查
async def check_database() -> None:
    # SELECT 1 是最轻量的“你还在吗”查询，不依赖任何业务表是否存在。
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    logger.info("数据库连接池初始化成功~✅️")
