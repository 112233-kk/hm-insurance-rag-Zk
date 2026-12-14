# =============================================================================
# 文件职责：产品模块的数据访问层（只写 SQL/ORM 查询，不做业务判断）。
# 链路位置：ProductService → 本文件 → PostgreSQL products 表。
# 对外提供：find_page（分页 + 总数）、find_candidates（按险种取候选）、list_product（全量）。
# =============================================================================
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from decimal import Decimal

class ProductRepository:
    def __init__(self, session: AsyncSession):
        # 不在这里开事务：事务边界交给上层 Service 决定，Repository 只负责执行查询。
        self.session = session

    async def find_page(
        self,
        category: str | None,
        product_name: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Product], int]:
        # 1.组装查询条件
        # 1.1.默认只查询active状态的产品
        # conditions 是“条件列表”，最后用 `.where(*conditions)` 一次性展开成多个 AND 条件。
        # 这样写比一串 if/elif 更清晰，也方便动态追加。
        conditions = [Product.status == "active"]
        # 1.2.如果有category，则添加category过滤
        if category:
            conditions.append(Product.category == category)
        # 1.3.如果有name，则添加模糊查询过滤
        if product_name:
            # ilike 是“不区分大小写的 LIKE”；% 是通配符，表示前后可以有任意字符。
            # 注意用户输入里的 % / _ 不会被转义，属于原样保留的行为。
            keyword = f"%{product_name.strip()}%"
            conditions.append(Product.name.ilike(keyword))
        # 2.查询总条数
        # 单独查一次 count：分页接口需要总数，而 LIMIT 之后的行数拿不到总数。
        total = await self.session.scalar(
            # *conditions :  status = "active" and category = "life" and name like "%保险%"
            select(func.count(Product.id)).where(*conditions)
        )

        # 3.查询分页数据
        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(Product.id.asc())
            # 页码从 1 开始，所以偏移量是 (page-1)*page_size；
            # 这里没有校验 page 是否为正数，负值属于调用方需要保证的边界。
            .offset((page - 1) * page_size) # 起点
            .limit(page_size)               # 每页大小
        )
        # scalars 返回的是“单列结果集”（这里是 Product 对象），.all() 取出成列表。
        return products.all(), total

    async def find_candidates(
            self,
            categories: list[str],
            # 实际语义：预算上限。SQL 里是 min_premium < premium_min。
            premium_min: Decimal | None,
            limit_per_category : int | None,
                        )-> list[Product]:
        # 每个险种查limit_per_category条，所以先定义list，收集结果,名字:candidate_products
        candidate_products: list[Product] = []
        # 利用dict去重，并保留调用方传入的险种顺序，然后遍历逐个查询
        # dict.fromkeys(categories) 会按“第一次出现”的顺序生成键，从而既去重又保序。
        # 为什么逐个险种查而不是一次 IN 查询？因为要“每个险种各取 N 条”，
        # 一次 IN + 全局 LIMIT 做不到按类别分别限量。
        #因为是多个值,
        for category in dict.fromkeys(categories):
            conditions = [Product.status == "active",
                      Product.category == category,]
            #select *
            # from products
            # where category == category
            # and status = "active"
            # and min_premium < premium_min
            # limit 5
            if premium_min is not None:
                # 注意：SQL 里 NULL 与任何值比较结果都是“未知”，
                # 所以 min_premium 为 NULL 的产品会被这条条件过滤掉（不会出现在候选里）。
                conditions.append(Product.min_premium < premium_min)
            products = await self.session.scalars(
                select(Product)
                .where(*conditions)
                .order_by(
                    # 先按价格从低到高；nullslast() 让价格为 NULL 的排最后，
                    # 避免 NULL 在 PostgreSQL 默认排序里跑到最前面。
                    Product.min_premium.asc().nullslast(),
                    # 价格相同时按 id 稳定排序，保证分页/多次查询结果可复现。
                    Product.id.asc(),
                )
                # limit_per_category 若为 None，SQLAlchemy 的 limit(None) 表示“不限制”。
                .limit(limit_per_category)
            )
            # extend 把本类别结果追加到总列表（不会像 append 那样产生嵌套列表）。
            candidate_products.extend(products.all())
        return  candidate_products
    #获取所有产品信息
    async def list_product(self):
        products = await self.session.scalars(
            select(Product).where(Product.status == "active")
        )
        return products.all()
