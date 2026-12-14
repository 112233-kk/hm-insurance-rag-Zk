# =============================================================================
# 文件职责：管理 LangGraph 的 Postgres 检查点（对话记忆的“存档柜”）。
# 链路位置：应用启动时 init_checkpointer() 建好连接池并建表 → 主图 compile 时使用 →
#           每次对话把消息状态写入数据库 → 应用关闭时 close_checkpointer()。
# 对外提供：checkpoint_pool、init_checkpointer()、close_checkpointer()。
# =============================================================================
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# 0.创建checkpointer专用连接池
# 为什么单独一个池？检查点读写在每次图执行时都会发生，频率很高；
# 和业务数据库共用一个池容易互相“抢连接”，分开更稳，也便于单独限制数量。
checkpoint_pool = AsyncConnectionPool(
    conninfo=settings.db.checkpoint_url,
    min_size=1,  # 池最小连接数
    max_size=5,  # 池最大连接数
    kwargs={
        "autocommit": True,  # 自动提交事务
        # prepare_threshold=0 关闭服务端预编译语句缓存，避免连接池复用连接时出现
        # “prepared statement already exists”这类问题（PgBouncer 场景常见）。
        "prepare_threshold": 0,  # 不做预准备sql
        "row_factory": dict_row,  # 查询结果以dict返回
    },
    open=False,  # 不自动创建连接
)

async def init_checkpointer() -> AsyncPostgresSaver:
    """初始化checkpointer"""

    # 1.初始化连接池
    # open() 开始建立连接；wait() 等到池里至少有一条可用连接，否则后续 setup 可能失败。
    await checkpoint_pool.open()  # 初始化连接
    await checkpoint_pool.wait()  # 等待连接池就绪

    # 2.创建checkpointer
    checkpointer = AsyncPostgresSaver(checkpoint_pool)
    # setup() 会在数据库里创建 LangGraph 需要的表（checkpoints、writes 等）。
    # 它是幂等的：表已存在时不会重复创建，所以每次启动调用都安全。
    await checkpointer.setup()
    logger.info("Checkpointer初始化成功~✅️")
    return checkpointer


async def close_checkpointer() -> None:
    """关闭Checkpointer连接池"""
    # 应用关闭时释放连接，避免数据库侧留下悬挂连接。
    await checkpoint_pool.close()
    logger.info("Checkpointer连接池已关闭")
