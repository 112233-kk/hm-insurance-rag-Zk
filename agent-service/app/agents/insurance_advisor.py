# =============================================================================
# 文件职责：初始化“推荐方案”子智能体（模型 + 两个查询工具 + 保险顾问提示词）。
# 链路位置：orchestrator 启动时调用一次 → 作为主图里的 recommendation_plan 节点 →
#           用户问题被路由到这里时，模型自行决定是否查产品/查条款。
# 对外提供：init_insurance_agent()（返回一个编译好的 Agent 图）。
# =============================================================================
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from app.agents.tools import query_candidate_products, query_product_clause
from app.core.config import settings
from app.core.logging import get_logger
logger = get_logger(__name__)


# 系统提示词就是模型的“岗位说明书 + 行为红线”。
# 这里明确要求“信息不足先追问、不要编造”，配合工具返回的真实资料来降低胡编概率。
SYSTEM_PROMPT = """
你是“安心保”的智能保险顾问。
你需要使用专业、准确、容易理解的语言回答用户的保险问题。
当信息不足时，应先向用户追问，不要编造保险产品或保障内容。
"""

# agent在整个系统中只需要创建一个
# `async` 是因为初始化模型客户端可能需要异步准备；图本身只编译一次，所有请求复用。
async def init_insurance_agent():
    """初始化保险顾问Agent"""

    # 1.初始化模型
    # extra_body={"thinking": {"type": "disabled"}}：关闭 DeepSeek 的“思考过程”输出，
    # 避免把推理片段也流给用户（也省 token）。
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )

    # 2.创建Agent
    # create_agent 会生成一个“模型思考 → 需要就调工具 → 看结果再思考 → 给最终回答”的循环图。
    # tools 里的两个函数会被包装成模型可调用的工具（名字和说明来自函数名与 docstring）。
    # checkpointer=True 不是“新建一个检查点对象”，而是表示：
    #   这个子图复用父图的 checkpointer，从而把子图私有状态也一起持久化。
    agent = create_agent(
        model=model,
        tools=[query_candidate_products,
               query_product_clause],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=True,
    )
    logger.info("保险理赔顾问Agent初始化成功~✅️")
    return agent
