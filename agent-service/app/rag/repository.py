# =============================================================================
# 文件职责：父知识块（parent_chunks）的数据访问层。
# 链路位置：入库 pipeline 调它删/写父块；在线检索 retriever 调它按 id 回表。
# 对外提供：delete_by_product_id、add_all、list_by_ids。
# =============================================================================
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.rag.models import ParentChunk


class ParentChunkRepository:
    def __init__(self,session:AsyncSession):
        self.session = session

    async def delete_by_product_id(self,product_id):
        # 批量 DELETE：按产品删除，供“重建某个产品知识库”时先清旧数据。
        # execute 会立即把 SQL 发给数据库（仍属于外层事务，最终由外层 commit）。
        await self.session.execute(
            delete(ParentChunk).where(ParentChunk.product_id==product_id)
        )

    def add_all(self,parent_chunks:list[ParentChunk]):
        # 注意：这是普通方法（没有 async），只是把对象登记到 Session；
        # 真正的 INSERT 由外层事务 commit 时统一执行。
        self.session.add_all(
            parent_chunks
        )


    async def list_by_ids(self, ids: list[str]):
        # in_ 生成 WHERE id IN (...)；传入的是字符串 id 列表，
        # 数据库驱动会做字符串→uuid 的隐式转换（依赖具体驱动行为，未显式转换）。
        # 返回顺序不保证与 ids 一致，调用方（retriever）会自行重排。
        result = await self.session.scalars(
            select(ParentChunk).where(ParentChunk.id.in_(ids))
        )
        return result.all()

