# =============================================================================
# 文件职责：RAG 组件的“装配车间”——创建向量库客户端、父子块流水线、检索器。
# 链路位置：app.main 启动时 import close_rag → 触发本文件；条款工具导入 retriever；
#           入库脚本自己另外创建一套（不用这里的单例）。
# 对外提供：pipeline（入库用）、retriever（在线检索用）、close_rag()。
# 注意：本文件在“导入时”就创建 Milvus 客户端与 Collection，属于偏重的初始化。
# =============================================================================
from langchain_milvus import BM25BuiltInFunction, Milvus
from langchain_ollama import OllamaEmbeddings
from dotenv import load_dotenv
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_milvus import BM25BuiltInFunction, Milvus
from app.core.config import settings
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import ParentChunkRetriever
# load_dotenv() 会把 .env 里的键值写入 os.environ。
# 为什么需要它？settings 只负责自己的字段；而 DashScopeEmbeddings 是第三方库，
# 它直接去读环境变量 DASHSCOPE_API_KEY，所以必须先把 .env 灌进环境变量。
load_dotenv()
"""初始化向量存储，会自动创建 Collection。"""
# DashScopeEmbeddings 只指定模型名，密钥自动从环境变量 DASHSCOPE_API_KEY 读取
_embeddings = DashScopeEmbeddings(model="text-embedding-v4")
_vector_store = Milvus(
    embedding_function=_embeddings,
    collection_name="insurance_collection",
    # 内置 BM25 稀疏向量：用中文分词器，让“住院医疗”这类关键词也能被精确命中。
    # 与稠密向量配合，形成“语义 + 关键词”的混合检索。
    builtin_function=BM25BuiltInFunction(
        analyzer_params={"type": "chinese"}
    ),
    # 同时启用两个向量字段：dense（语义向量）和 sparse（BM25 稀疏向量）。
    vector_field=["dense", "sparse"],
    connection_args={"uri": settings.rag.milvus_url},
    # 主键由 Milvus 自动生成；本项目用 metadata 里的 parent_id / product_id 做关联。
    auto_id=True,
)


# 3.创建模块级Pipeline和Retriever
# 单例：整个进程共用一套，避免每次请求都新建客户端。
pipeline = RAGPipeline(_vector_store)
retriever = ParentChunkRetriever(_vector_store)


def close_rag() -> None:
    """关闭RAG组件"""
    # pipeline.close() 关闭的是 MinerU 解析客户端；
    # 下面关闭 Milvus 客户端连接。数据库连接池由 infra/database.py 单独关闭。
    pipeline.close()
    _vector_store.client.close()

__all__ = ['pipeline', 'retriever', 'close_rag']
