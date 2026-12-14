# =============================================================================
# 文件职责：闲聊子图——处理“与保险无关的普通聊天”，并把话题温和拉回业务。
# 链路位置：orchestrator 主图的 chitchat 节点；只有意图识别为 chitchat 时进入。
# 对外提供：init_chitchat_agent()（返回编译好的子图）。
# =============================================================================
from typing import NotRequired

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, SystemMessage
from langgraph.graph import StateGraph

from app.agents.schemas import InsuranceAgentState
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

SYSTEM_MESSAGE = """
你是《安心保》商城智能客服，负责处理与保险业务无关的普通聊天。

要求：
1. 回复友好、自然，最多两句话。
2. 不假装有个人经历、情感、实时信息或外部能力。
3. 不回答医疗、法律、投资等高风险专业建议。
4. 每次回复都自然引导用户回到保险产品、投保或理赔业务。
5. 超出能力范围时，如实说明无法提供。
""".strip()

# 连续闲聊的上限：超过之后不再继续闲聊，而是固定把话题拉回业务。
MAX_CHITCHAT_COUNT = 3


class ChitchatState(InsuranceAgentState):
    """闲聊子Agent状态"""

    # NotRequired[int] 表示“这个字段可以有，也可以没有”；
    # 这样第一轮没有计数时，不用强行塞一个默认值。
    # 子图状态继承主图状态，所以 messages / previous_workflow 等字段它也能读到。
    chitchat_count: NotRequired[int]


class ChitchatAgent:

    def __init__(self) -> None:
        # 闲聊也走同一个 DeepSeek 模型；关闭 thinking，避免把推理内容混进闲聊回复。
        self.model = init_chat_model(
            model=settings.llm.chat_model,
            model_provider="deepseek",
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )

    async def handle_chitchat(
        self,
        state: ChitchatState,
    ) -> dict:
        # 取出本轮之前的闲聊计数；没有就当 0。
        count = state.get("chitchat_count", 0)

        # 上一轮不是闲聊，重新开始计数
        # 为什么看 previous_workflow 而不是 active_workflow？
        # 因为 route_node 在进入子图前已经把 active_workflow 写成本轮的 chitchat 了，
        # 只有 previous_workflow 才代表“上一轮”的情况。
        if state.get("previous_workflow") != "chitchat":
            count = 0

        logger.info("处理闲聊消息", chitchat_count=count)

        # 达到上限后不再调用模型（省钱、也避免无限闲聊），直接返回固定引导语。
        if count >= MAX_CHITCHAT_COUNT:
            return {
                "messages": [
                    AIMessage("我主要协助处理保险产品、投保和理赔咨询，请告诉我想办理或了解的事项。")
                ]
            }

        # 把系统提示词 + 全部历史消息一起发给模型。
        # `[*state["messages"]]` 是列表解包：等价于把历史消息逐条拼进新列表。
        response = await self.model.ainvoke(
            [SystemMessage(content=SYSTEM_MESSAGE), *state["messages"]]
        )
        # 返回更新：messages 会被 reducer 追加；chitchat_count 覆盖为新值。
        return {
            "messages": [response],
            "chitchat_count": count + 1,
        }

    def build(self):
        # 子图只做一件事：处理闲聊。所以入口和结束点都指向同一个节点。
        builder = StateGraph(ChitchatState)
        builder.add_node("handle_chitchat", self.handle_chitchat)
        builder.set_entry_point("handle_chitchat")
        builder.set_finish_point("handle_chitchat")

        # 使用父Graph提供的Checkpointer，保存子图私有状态
        # 这里传 True 而不是某个对象：表示“借用父图的 checkpointer”，
        # 于是 chitchat_count 这类子图私有字段也能被持久化。
        return builder.compile(checkpointer=True)


def init_chitchat_agent():
    # 工厂函数：orchestrator 只需要拿到“编译好的子图”，不关心内部类结构。
    return ChitchatAgent().build()
