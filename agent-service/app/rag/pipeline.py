# =============================================================================
# 文件职责：RAG 离线入库流水线——PDF 解析 → Markdown 修复 → 父/子块切分 → 写 Milvus 与 Postgres。
# 链路位置：由 scripts/ingest_rag.py 或 app.rag.pipeline 单例使用；不参与在线请求。
# 对外提供：RAGPipeline（ingest / save_child / save_parent / hander_child_parent / product / close）。
# 一句话原理：父块给模型“完整一节”，子块给检索“精准命中”；两者用 parent_id 关联。
# =============================================================================
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

from langchain_core.documents import Document
from langchain_milvus import Milvus, BM25BuiltInFunction
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from mineru import MinerU

from app.core.config import settings
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.rag.models import ParentChunk
from app.rag.repository import ParentChunkRepository

load_dotenv()
# 这个提示词用于“修复 MinerU 解析出的 Markdown”。
# 为什么需要修复？PDF 里的表格/多栏排版会让解析出的标题层级错乱，
# 而父块切分完全依赖标题层级，所以必须先让结构正确。
MARKDOWN_OPTIMIZATION_PROMPT = """
下面这份Markdown文档是从保险条款PDF解析得来，由于PDF中的各个小节是以表格形式存在，所以解析时出现错乱。你分析内容，帮我转为格式正确的Markdown，特别是标题编号要正确。
- 标题等级要从1级标题开始，逐层增加，目录和文档名不计入标题等级。
- 输出结果中不要包含正文开始之前的部分。
- 输出结果只包含Markdown正文，不要解释或代码围栏。
- 不要修改保险条款。
""".strip()
# 1.初始化向量模型






class RAGPipeline:
    def __init__(self,vector_store:Milvus):
        # 创建客户端，Precision 模式，需要Token
        # 注意：这一步会校验/使用 MINERU_TOKEN；没有 Token 时构造失败。
        self.vector_store = vector_store
        self.client = MinerU(settings.rag.mineru_token)
        # 这里直接写死了模型名 "deepseek-v4-flash"，没有读 settings.llm.chat_model；
        # 所以改 .env 的 CHAT_MODEL 不会影响“Markdown 修复”用的模型（原样保留）。
        self.llm = init_chat_model(
            "deepseek-v4-flash",
            api_key=settings.llm.api_key,
            extra_body={'thinking': {'type': 'disabled'}},
            max_tokens=10000
        )
        # 1.准备TextSpliter
        # 1.1.markdown切分器，切父块
        # 按 Markdown 标题层级切：每个 h1/h2/h3/h4 小节成为一个“父块”。
        # strip_headers=True 表示把标题文字从正文里去掉（标题信息仍保存在 metadata 中）。
        self.markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "h1"),
                ("##", "h2"),
                ("###", "h3"),
                ("####", "h4"),
            ],
            strip_headers=True,  # 正文中是否去除标题信息
        )
        # 1.2.递归切分器，切子块
        # 在父块内部再切小：优先按段落、换行、句号切；切不动才按逗号，最后按字符。
        # chunk_overlap=50：相邻子块重叠 50 字，避免答案正好被切断在边界上。
        # keep_separator="end"：分隔符保留在上一块末尾，读起来更自然。
        self.child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,  # 每块大小
            chunk_overlap=50,  # 每块重叠
            separators=["\n\n", "\n", "。", "；", ";", "，", ","],
            keep_separator="end",
        )


#离线阶段的主函数
# 处理单个产品：解析 → 切分 → 写子块（Milvus）→ 写父块（Postgres）。
    async def ingest(self,product:Product):
        # 二、文档解析
        markdown = await self.product(product)
        # 四、文档切分
        child_chunks, parent_chunks = await self.hander_child_parent(markdown, product)
        # 五、存入向量库
        await self.save_child(child_chunks, product)
        # 六、父块入数据库
        await self.save_parent(parent_chunks, product)




    async def save_child(self, child_chunks: list[Document], product: Product):
        # 3.删除旧文档
        # 先按 product_id 删除旧向量，再写入新向量——这样脚本可以反复执行，不会重复堆积。
        # 注意：delete / add_documents 是同步阻塞调用，这里没有 await；
        # 因为入库是离线脚本，不追求并发，所以可以接受（原样保留）。
        self.vector_store.delete(expr=f"product_id=={product.id}")
        # 4.添加新文档
        self.vector_store.add_documents(child_chunks)

    async def save_parent(self, parent_chunks: list[ParentChunk], product: Product):
        # 父块写库也用“先删后插”，并且放在同一个事务里：要么全换成功，要么保持旧数据。
        async with AsyncSessionFactory() as session:
            async with session.begin():
                repository = ParentChunkRepository(session)
                # 先删除旧数据
                await repository.delete_by_product_id(product.id)
                # 再添加新数据
                repository.add_all(parent_chunks)

    async def hander_child_parent(self, markdown: str | list[str | dict[Any, Any]], product: Product) -> tuple[
        list[Document], list[ParentChunk]]:
        # 2.先用markdown切分，得到父块小节信息
        # 每个 section 是一个 Document：page_content 是正文，metadata 里存 h1/h2/h3/h4。
        sections = self.markdown_splitter.split_text(markdown)
        # 3.处理父子块
        parent_chunks: list[ParentChunk] = []
        child_chunks: list[Document] = []

        # 3.1.遍历父块小节
        for i, section in enumerate(sections):
            # 3.1.生成章节路径，section.metadata就是每一级标题的字典，values刚好得到标题列表
            # 例如 {"h1": "第三章", "h2": "保险责任"} → ["第三章", "保险责任"]。
            # 这个路径会写进父块，也会拼到每个子块正文前，避免子块“断章取义”。
            section_path = list(section.metadata.values())
            # 3.2.组织 parent_chunk
            parent = ParentChunk(
                # 主键在 Python 侧生成，便于马上把 parent_id 写进子块 metadata。
                id=uuid4(),
                product_id=product.id,
                content=section.page_content,
                section_path=section_path,
                clause_name=product.clause_name
            )
            # print(f"-------------第{i}父块信息------------------------")
            # print(parent)
            parent_chunks.append(parent)

            # 3.3.重新组织section的metadata，会作为所有子块的metadata
            # 子块只需要这两个关联键：
            #   product_id → 检索时按产品过滤
            #   parent_id  → 命中后回表取父块正文
            # 这里直接覆盖原 metadata，标题路径已经另存在 section_path 里了。
            section.metadata = {
                "product_id": product.id,
                "parent_id": str(parent.id)
            }
            # 3.4.切分section，生成child的Document列表，并且沿用section的metadata
            # split_documents 会为每个子块复制一份 metadata。
            children = self.child_splitter.split_documents([section])
            # 3.5.把父的section_path拼接到子content中，使信息完整
            section_path_header = "\n".join(section_path) + "\n"
            for c in children:
                # 拼上“章节路径”后再向量化：检索时即使子块很短，也带着上下文语义。
                c.page_content = section_path_header + c.page_content
                # print(c)
                # print("-----------------------2")
            child_chunks.extend(children)
            # print(f"-------------第{i}父块下的子块信息------------------------")
            # print(children)
        return child_chunks, parent_chunks

    async def product(self, product: Product) -> str | list[str | dict[Any, Any]]:
        # 解析文件
        # 注意：这里是相对路径，取决于“运行脚本时的工作目录”。
        # 按字面含义，只有在 agent-service/scripts 目录下运行，才会指向 agent-service/data/raw/kb。
        # 在 agent-service 目录直接运行会指向仓库根的 data/raw/kb（不存在）。属于路径隐患，未改动。
        result = self.client.extract(f"../data/raw/kb/{product.clause_name}")
        # 三、文档优化

        # llm.invoke 是同步调用，会阻塞当前事件循环；入库脚本是单任务，影响可接受。
        response = self.llm.invoke([
            {"role": "system", "content": MARKDOWN_OPTIMIZATION_PROMPT},
            {"role": "user", "content": result.markdown},
        ])
        markdown = response.content
        return markdown

    def close(self):
        # 关闭 MinerU 客户端，释放其内部资源；向量库客户端由调用方单独关闭。
        self.client.close()
