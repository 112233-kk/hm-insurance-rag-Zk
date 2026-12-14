# =============================================================================
# 文件职责：给大模型使用的两个“查询工具”——查候选产品、查保险条款。
# 链路位置：推荐 Agent / 理赔 Agent 在思考时决定调用哪个工具 →
#           工具本文件执行真实查询（Postgres / Milvus+父块）→ 结果回传给模型。
# 对外提供：query_candidate_products、query_product_clause。
# 重要：@tool 会把函数的 docstring 当作“工具说明书”发给模型，
#       所以这里的 Args 说明不只是写给人看的，改它可能改变模型的调用行为。
# =============================================================================
from decimal import Decimal

from langchain.tools import tool
from fastapi.encoders import jsonable_encoder
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.modules.product.service import ProductService
logger = get_logger(__name__)
# @tool 把普通函数变成 LangChain 的 Tool：
#   - 函数名 → 工具名
#   - 参数类型 + docstring → 工具的参数 Schema
#   - 函数体 → 真正执行的动作
@tool
async def query_candidate_products(
    categories: list[str],
    # 实际是“预算上限”：只返回 min_premium < premium_min 的产品（见 Repository）。
    premium_min: Decimal | None = None,
    limit_per_category: int = 5
):
    """
    根据险种和保费条件查询可用于推荐的候选保险产品。当用户咨询具体保险产品或需要保险产品推荐时使用。

    Args:
        categories: 产品分类列表，可选值为 medical、critical_illness、life、accident。
        premium_min: 最低保费上限，可选参数，只返回最低保费小于该值的产品。
        limit_per_category: 每个险种最多返回的产品数量，可选参数，默认5。
    """
    logger.info("工具被调用了~✅️")
    # 工具不是在 FastAPI 请求里执行的，拿不到 Depends 注入的 Session，
    # 所以这里自己开一个会话（用完由 async with 自动关闭）。
    async with AsyncSessionFactory() as session:
        # 1.初始化Service
        service = ProductService(session)
        # 2.调用Service，得到候选产品
        products: list[Product] = await service.list_candidates(
            categories,
            premium_min,
            limit_per_category
        )
        # 3.返回给AI，最好把Product处理成json返回
        # 为什么必须转 JSON？因为工具结果最终要变成 ToolMessage 的文本内容交给模型；
        # Decimal / datetime / UUID 这类对象不能直接序列化，jsonable_encoder 负责转换。
        return jsonable_encoder(products)

@tool
async def query_product_clause(
        query: str,
        product_id: int,
) -> str:
    """查询指定保险产品的条款内容。

    Args:
        query: 需要从保险条款中查询的问题。
        product_id: 保险产品ID。
    """
    # 延迟导入：app.rag 在导入时就会创建 Milvus 客户端。
    # 放在函数里 import，可以避免“只是启动服务、并未用到条款工具”时就强依赖向量库；
    # 也能减少模块循环导入的风险。
    from app.rag import retriever

    # 在线 RAG 三步：Milvus 混合检索拿子块 → 按 parent_id 查 Postgres 父块 → 返回文本。
    chunks = await retriever.retrieve(query, product_id)
    if not chunks:
        # 没有命中时不要返回空字符串：模型看到“没有查到你”会更容易如实说明，而不是硬编。
        return "没有查询到相关保险条款。"
    logger.info("条款工具被调用了~✅️")
    # 拼成“章节 + 正文”的可读文本；section_path 是切分时保留的层级路径，
    # 让模型知道这段话出自条款的哪一章。
    return "\n\n".join(
        f"章节：{' > '.join(chunk.section_path)}\n"
        f"内容：{chunk.content}"
        for chunk in chunks
    )
