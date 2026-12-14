# =============================================================================
# 文件职责：产品模块的“出参模型”，规定接口返回哪些字段、字段类型是什么。
# 链路位置：Repository 查出 ORM 对象 → router 用本模型序列化成 JSON → 前端 types.ts 对应接收。
# 对外提供：ProductResponse。
# =============================================================================
from decimal import Decimal
from pydantic import BaseModel, field_validator


class ProductResponse(BaseModel):
    """保险产品响应结果"""

    # 字段名与前端 types.ts 的 Product 基本一一对应，改这里通常要同步改前端。
    id: int
    name: str
    clause_name: str
    category: str
    insurer: str
    image_url: str
    description: str
    # Decimal 会被 Pydantic 序列化成字符串/数字（取决于配置），前端用它展示价格。
    # `| None` 表示数据库里该字段可能为空。
    min_premium: Decimal | None
    max_premium: Decimal | None
    target_group: str | None
    # highlights 在数据库是 ARRAY(Text)，在 JSON 里就是字符串数组。
    highlights: list[str]
    status: str

    @field_validator("highlights", mode="before")
    @classmethod
    def normalize_highlights(cls, value: list[str] | None) -> list[str]:
        # mode="before" 表示“在 Pydantic 做类型校验之前”先处理原始值：
        # 数据库里可能是 NULL，而声明类型是 list[str]（不允许 None），
        # 这里把 None 统一变成空数组，避免校验失败。
        # `value or []` 是惯用写法：None、空列表、空字符串都会得到 []。
        return value or []
