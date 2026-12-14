# =============================================================================
# 文件职责：parent_chunks 表的 ORM 模型（RAG 的“父块”原文）。
# 链路位置：入库时由 pipeline 写入；在线检索时由 retriever 按 id 读出。
# 对外提供：ParentChunk（表名 parent_chunks）。
# =============================================================================
from uuid import UUID

from sqlalchemy import ARRAY, BigInteger, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin


class ParentChunk(Base, CreateAtMixin):
    """父知识块"""

    __tablename__ = "parent_chunks"

    # 主键由入库代码显式传入 uuid4（不是数据库自增），
    # 因为要先把 id 写进子块 metadata，再写库。
    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
    )
    product_id: Mapped[int] = mapped_column(BigInteger)
    # 注意：deploy/postgres/init/02-init-agent-schema.sql 里没有这一列；
    # 若只用该 SQL 建库，ORM 查询会带上 clause_name，可能报“列不存在”。
    # 仓库内没有找到其他迁移脚本，实际建库方式未确认（本次只加注释，未改代码）。
    clause_name: Mapped[str] = mapped_column(String(300))
    # section_path 是 Markdown 标题层级列表，例如 ["第三章", "保险责任"]。
    # default=list：不传时给一个空列表（注意不要写成 default=[]，那是所有实例共享同一个列表）。
    section_path: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        default=list,
    )
    content: Mapped[str] = mapped_column(Text)
