# =============================================================================
# 文件职责：产品模块的 HTTP 接口层（只做参数接收、调用 Service、包装响应）。
# 链路位置：浏览器 /api/v1/products → 本文件 → ProductService → Repository → products 表。
# 对外提供：GET /api/v1/products（分页列表）、GET /api/v1/products/candidates（按险种取候选）。
# =============================================================================
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.schemas import PageResult
from app.infra.database import get_session
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService
from decimal import Decimal
from typing import Annotated
# prefix 统一前缀，tags 只影响 /docs 文档里的分组显示。
router = APIRouter(prefix="/api/v1/products", tags=["产品相关接口"])

# response_model 会按 ProductResponse 的字段裁剪/校验返回值，避免把数据库内部字段直接暴露给前端。
@router.get("", response_model=PageResult[ProductResponse])
# 路径写成 "" 表示“就是 prefix 本身”，即 /api/v1/products。
async def query_product_page(
    # 这些不带 Query() 的参数，FastAPI 默认当作查询参数（?category=...&page=...）；
    # 类型是 `str | None` 表示可以不传。
    category: str | None = None,
    product_name: str | None = None,
    page: int = 1,
    page_size: int = 20,
    # Depends(get_session)：FastAPI 在进入函数前先创建 Session，请求结束后自动关闭。
    session: AsyncSession = Depends(get_session)
):
    # 1.获取Service
    # 这里手写 Service 而不是用 Depends，是因为 Service 需要 Session 作为构造参数。
    service = ProductService(session)
    # 2.查询
    products, total = await service.query_product_page(category, product_name, page, page_size)
    # 3.封装结果返回
    # PageResult 是泛型模型：items 的类型由 response_model 里的 ProductResponse 决定。
    return PageResult(
        items = products, # list[Product]
        page = page,
        page_size = page_size,
        total = total
    )
# 注意：这个路径必须声明在可能存在的动态路径之前，否则 /candidates 可能被当成某个 id；
# 当前产品模块没有 /{id} 路由，所以顺序上没问题。
@router.get("/candidates", response_model=list[ProductResponse])
async def list_candidates(
    # Query(min_length=1) 作用在“列表”上，表示这个数组至少要有 1 个元素，
    # 例如 ?categories=medical&categories=critical_illness。
    categories: list[str] = Query(min_length=1),
    # 参数名沿用 premium_min；实际在 Repository 里是“预算上限”（min_premium < premium_min），
    # 属于历史命名，未改动。
    premium_min: Decimal | None = None,
    limit_per_category: int = 5,
    session: AsyncSession = Depends(get_session)
) -> list[ProductResponse]:
    # 1.获取Service
    service = ProductService(session)
    # 2.查询结果
    # 这里同时写了返回类型注解和 response_model，效果重复但无害，保留原样。
    return await service.list_candidates(
        categories=categories,
        premium_min=premium_min,
        limit_per_category=limit_per_category,
    )
