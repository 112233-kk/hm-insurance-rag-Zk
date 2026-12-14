# =============================================================================
# 文件职责：RAG 在线检索器——在 Milvus 里找子块，再回 Postgres 取父块正文。
# 链路位置：Agent 工具 query_product_clause → 本文件 → Milvus（召回/重排）
#           → PostgreSQL parent_chunks（回表）→ 工具拼文本给模型。
# 对外提供：create_cross_encoder_ranker()、ParentChunkRetriever.retrieve()。
# 大白话：先在“便利贴墙”上找到最相关的几张便利贴，再顺着编号翻回整页原文。
# =============================================================================
from langchain_milvus import Milvus

from pymilvus import FunctionType,Function

from app.infra.database import AsyncSessionFactory
from app.rag.repository import ParentChunkRepository


# cross-encoder 函数定义
# 这是 Milvus 的“内置重排函数”声明：不是本地跑模型，而是让 Milvus 在检索阶段
# 调用阿里百炼的 rerank 服务，对候选结果重新打分。
def create_cross_encoder_ranker(queries: list[str]):
    return Function(
        name="dashscope_semantic_ranker",  # ranker名词，唯一即可
        input_field_names=["text"],  # 原始文档字段
        function_type=FunctionType.RERANK,  # ranker类型，这里是固定值
        params={
            "reranker": "model",  # rerank类型，基于模型rerank，也就是cross-encoder
            "provider": "ali",  # rerank模型提供者
            "model_name": "gte-rerank-v2",  # rerank模型名称
            "queries": queries,  # 查询条件
            "max_client_batch_size": 5,  # 向模型发送请求时的批处理限制
        },
    )
class ParentChunkRetriever:
    def __init__(self,vector_store:Milvus):
        # 传入的是 app/rag/__init__.py 里创建好的全局向量库客户端。
        self.vector_store = vector_store

    # 定义检索召回
    async def retrieve(self,query:str,product_id:int):
        # 查询向量库数据信息
        child_chunks = await self.vector_store.asimilarity_search(
            query=query,
            # k=4：最终返回 4 个子块；
            # fetch_k=10：先粗排取 10 个候选，再交给 reranker 精排出 4 个。
            # 只对少量候选做重排，是在“准”和“快”之间取平衡。
            k=4,
            fetch_k = 10,
            # expr 是 Milvus 的过滤表达式：只在当前产品的子块里检索，
            # 防止用 A 产品的条款回答 B 产品的问题。
            expr=f"product_id == {product_id}",
            # 传入重排函数（声明式配置），Milvus 会在服务端完成重排。
            reranker = create_cross_encoder_ranker([query])
        )

        # 获取parent_id
        # 子块 metadata 里存的是字符串形式的 parent_id（入库时 str(parent.id)）。
        parent_ids =[
            child_chunk.metadata["parent_id"]
            for child_chunk in child_chunks
        ]
        # 去重后的parent_id列表
        # 同一个父块可能命中多个子块；用 dict.fromkeys 既去重又保留“首次命中”的顺序。
        parent_ids = list(dict.fromkeys(parent_ids))

        # 根据parent_id查询父快信息
        # 这里单独开会话而不是复用请求里的 Session：检索器可能被工具在任意上下文调用。
        async with AsyncSessionFactory() as session:
            repository = ParentChunkRepository(session)
            parent_chunks = await repository.list_by_ids(parent_ids)

        # 封装父块字典信息
        # 数据库返回的顺序不保证与传入 id 顺序一致，所以先建 map，再按原顺序重排。
        parent_chunks_map = {
            str(parent_chunk.id):parent_chunk # 推导式结果
            for parent_chunk in  parent_chunks # 推导式
        }

        # 根据子块的顺序返回父块文档信息
        # 若某个 parent_id 在数据库里找不到，这里会抛 KeyError（说明父子数据不一致）；
        # 正常情况下入库是先写父再写子，不会出现缺失。
        parent_chunks =[
            parent_chunks_map[parent_id]
            for parent_id in parent_ids
        ]

        return parent_chunks

