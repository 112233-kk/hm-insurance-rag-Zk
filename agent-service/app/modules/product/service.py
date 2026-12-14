# =============================================================================
# 文件职责：产品模块的业务层（目前主要是把 Repository 的查询转发出去）。
# 链路位置：router → 本文件 → ProductRepository → PostgreSQL products 表。
#           推荐 Agent 的工具 query_candidate_products 也会直接 new 一个本类来查产品。
# 对外提供：ProductService.query_product_page / list_candidates / list_products。
# =============================================================================
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Product
from .repository import ProductRepository
from decimal import Decimal
# 说明：本层目前没有额外业务规则（比如权限、缓存），只是“薄薄的一层转发”。
# 保留这一层的好处是：以后要加业务判断时，不用去改 router 或 repository。
class ProductService:

    def __init__(self, session: AsyncSession):
        # 每个请求一个 Session，Service 把它传给 Repository，二者共享同一个数据库事务上下文。
        self.session =session
        self.repository = ProductRepository(session) #创建ProductRepository对象,用于调用该对象的方法

    async def query_product_page(
        self,
        # 这里标成 str，但 router 实际可能传 None；因为 Python 不做运行时类型检查，所以不会报错。
        # 类型标注与真实调用不一致，属于原样保留的小瑕疵（不影响运行）。
        category: str,
        product_name: str,
        page: int,
        page_size: int
    ) -> tuple[list, int]:
        # 返回 (当前页产品列表, 总条数)，total 用来让前端算总页数。
        return await self.repository.find_page(
            category,
            product_name,
            page,
            page_size
        )

    async def list_candidates(
            self,
            categories: list[str],
            # 参数名叫 premium_min，但 Repository 里用的是 `min_premium < premium_min`，
            # 所以真实语义是“预算上限”，不是“最低保费”。
            premium_min: Decimal | None,
            limit_per_category: int,
    ) -> list[Product]:
        return await self.repository.find_candidates(
            categories=categories,
            premium_min=premium_min,
            limit_per_category=limit_per_category,
        )
    #查询产品-业务层
    async def list_products(self):
        # 目前没有 router 使用这个方法；Agent 工具可能在未来复用它。
        return await self.repository.list_product()
