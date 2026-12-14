# =============================================================================
# 文件职责：离线构建 RAG 知识库的入口脚本（不是 Web 服务的一部分）。
# 链路位置：手动执行 python ingest_rag.py → 查所有 active 产品 →
#           逐个调用 RAGPipeline.ingest() → 写 Milvus（子块）+ Postgres（父块）。
# 对外提供：无（脚本）；执行方式见文件末尾 `if __name__ == "__main__"`。
# =============================================================================
import asyncio
import sys
from pathlib import Path

# 把 agent-service 目录塞进 sys.path，这样直接运行脚本时也能 `import app.*`。
# parents[1]：当前文件在 scripts/ingest_rag.py → [0]=scripts，[1]=agent-service。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_milvus import BM25BuiltInFunction, Milvus

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.infra.database import AsyncSessionFactory, close_database
from app.modules.product.models import Product
from app.modules.product.service import ProductService
from app.rag.pipeline import RAGPipeline

# 加载 .env 到环境变量（DashScopeEmbeddings 等依赖运行时从 os.environ 读取密钥）
# 这里显式传入 PROJECT_ROOT / ".env"，不依赖当前工作目录，比 app/rag/__init__.py 里的无参调用更稳。
load_dotenv(PROJECT_ROOT / ".env")
configure_logging(settings.logging.level)
logger = get_logger(__name__)


def create_vector_store() -> Milvus:
    """初始化向量存储，会自动创建 Collection。"""
    # 这段配置和 app/rag/__init__.py 基本重复。为什么不直接 import app.rag？
    # 因为那会在 import 时创建一整套全局单例；脚本选择自己建一套，生命周期更可控。
    # DashScopeEmbeddings 只指定模型名，密钥自动从环境变量 DASHSCOPE_API_KEY 读取
    embeddings = DashScopeEmbeddings(model="text-embedding-v4")
    return Milvus(
        embedding_function=embeddings,
        collection_name="insurance_collection",
        # BM25 稀疏向量 + 中文分词，与线上检索的集合配置保持一致，否则写入的集合不可用。
        builtin_function=BM25BuiltInFunction(
            analyzer_params={"type": "chinese"}
        ),
        vector_field=["dense", "sparse"],
        connection_args={"uri": settings.rag.milvus_url},
        auto_id=True,
    )


async def find_all_products() -> list[Product]:
    """通过业务层 service 查询全部 active 产品。"""
    # 只读查询，不需要 commit；async with 结束时自动关闭 Session。
    async with AsyncSessionFactory() as session:
        service = ProductService(session)
        return await service.list_products()


async def main() -> None:
    # 先建向量库（可能触发集合创建）与流水线（会创建 MinerU 客户端和修复用 LLM）。
    vector_store = create_vector_store()
    pipeline = RAGPipeline(vector_store)

    try:
        products = await find_all_products()
        logger.info("开始构建RAG知识库", product_count=len(products))

        # start=1 让进度显示为 1/10 而不是 0/9，更符合人的阅读习惯。
        for index, product in enumerate(products, start=1):
            logger.info(
                "开始处理保险产品",
                progress=f"{index}/{len(products)}",
                product_id=product.id,
                product_name=product.name,
            )
            # 每个产品内部会“先删旧数据、再写新数据”，所以脚本可重复执行。
            await pipeline.ingest(product)

        logger.info("RAG知识库构建完成", product_count=len(products))
    finally:
        # finally 保证即使中途某个 PDF 解析失败，也会释放外部连接，不会把进程卡住。
        # 释放 MinerU 解析客户端与 Milvus 连接，并关闭数据库连接池
        pipeline.client.close()
        vector_store.client.close()
        await close_database()


if __name__ == "__main__":
    # asyncio.run 创建事件循环并执行 main()，是“同步脚本里跑异步代码”的标准入口。
    # 注意：脚本里的相对路径 ../data/raw/kb/... 与“运行目录”有关，建议在 scripts 目录下执行。
    asyncio.run(main())
