# =============================================================================
# 文件职责：初始化“理赔咨询”子智能体（提示词偏报案/材料/流程）。
# 链路位置：orchestrator 启动时调用一次 → 作为主图里的 claim 节点 →
#           意图识别为 claim 的请求会进入这里。
# 对外提供：init_claim_agent()（返回编译好的 Agent 图）。
# 注意：当前理赔与推荐共用同一组工具，没有专门的“理赔进度/报案”查询工具。
# =============================================================================
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from app.agents.tools import query_candidate_products, query_product_clause
from app.core.config import settings
from app.core.logging import get_logger
logger = get_logger(__name__)


# 理赔提示词的三个重点：
#   1) 只回答基础流程/材料类问题；
#   2) 信息不足先追问（险种、出险时间、事故情况）；
#   3) 不做赔付承诺，责任认定以正式审核为准（合规红线）。
SYSTEM_PROMPT = """
你是“安心保”的智能保险理赔顾问。
能够回答报案入口、理赔流程和常见材料等基础问题。
信息不足时主动追问险种、出险时间和事故情况。
不确定是否属于保险责任时，明确提示以正式审核结果为准，不要承诺赔付
"""

# agent在整个系统中只需要创建一个
async def init_claim_agent():
    """初始化保险顾问Agent"""

    # 1.初始化模型
    # 与推荐 Agent 使用同一个模型与同样的“关闭思考”配置，保证体验一致。
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )

    # 2.创建Agent
    # 工具集与推荐 Agent 相同：可以查产品、查条款；
    # 但理赔场景目前没有专门的理赔数据接口（原样保留）。
    agent = create_agent(
        model=model,
        tools=[query_candidate_products,
               query_product_clause],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=True,
    )
    logger.info("保险顾问Agent初始化成功~✅️")
    return agent
