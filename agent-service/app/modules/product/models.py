# =============================================================================
# 文件职责：products 表的 ORM 模型（把 Python 类映射成数据库表）。
# 链路位置：Repository 用它写查询 → 查出的对象被 ProductResponse 序列化给前端 / 交给模型工具。
# 对外提供：Product（表名 products）。
# =============================================================================
from decimal import Decimal

from sqlalchemy import ARRAY, BigInteger, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class Product(Base, CreateAtMixin, UpdateAtMixin):
    """保险产品"""

    # __tablename__ 必须与数据库里的真实表名一致，否则查询会找不到表。
    __tablename__ = "products"

    # Mapped[...] 是“类型标注 + 自动建列”的组合写法：
    # Mapped[int] 表示非空 int，Mapped[Decimal | None] 表示可为空。
    # BigInteger 对应数据库 BIGINT；primary_key 表示主键。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # clause_name 是条款 PDF 的文件名/标识，RAG 入库脚本靠它定位文件。
    clause_name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(50))
    insurer: Mapped[str] = mapped_column(String(120))
    # 注意：这里允许 NULL，但 ProductResponse 把它声明为 str；
    # 如果库里真的是 NULL，响应序列化会因类型校验失败（是否会出现取决于数据，未确认）。
    image_url: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # Numeric(14, 2)：总共 14 位数字，其中 2 位小数，适合金额。
    min_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    max_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    target_group: Mapped[str | None] = mapped_column(String(300))
    # ARRAY(Text)：PostgreSQL 的文本数组，对应 JSON 里的 ["亮点1", "亮点2"]。
    highlights: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    # default 是 Python 侧默认值（ORM 插入时用），server_default 是数据库侧默认值（原生 SQL 插入时也生效）；
    # 两个都写，保证无论从哪条路径插入都有默认状态。
    status: Mapped[str] = mapped_column(
        String(30),
        default="active",
        server_default="active",
    )
