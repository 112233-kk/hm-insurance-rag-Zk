# =============================================================================
# 文件职责：定义“通用分页返回结构”，让所有列表接口的响应格式保持一致。
# 链路位置：service 返回分页数据 → router 直接返回该 Pydantic 模型 → FastAPI 自动转 JSON。
# 对外提供：PageResult[T]（泛型模型）。
# =============================================================================
from typing import Any, TypeVar, Generic

from pydantic import BaseModel, ConfigDict

# 定义一个通用 泛型
# T 是“占位类型”：调用方写 PageResult[Product] 时，items 里就是 Product 列表。
T = TypeVar("T")

class PageResult(BaseModel, Generic[T]):
    """通用分页结果"""

    # items：当前页的数据；page/page_size：第几页、每页多少条；total：符合条件的总条数。
    # 前端可以用 total 和 page_size 算总页数，不必再单独请求一次。
    items: list[T]
    page: int
    page_size: int
    total: int
