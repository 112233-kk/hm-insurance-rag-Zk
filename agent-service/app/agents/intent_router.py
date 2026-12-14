# =============================================================================
# 文件职责：意图识别器——判断用户这轮消息该进哪个工作流。
# 链路位置：orchestrator 的 route_node 调用 route()；结果决定 goto 到哪个子图。
# 对外提供：intent_router（模块级单例对象）、IntentRouter.route()、以及寒暄匹配辅助函数。
# 设计要点：先用正则规则处理简单寒暄，再用大模型做结构化分类——快、省、稳 + 覆盖复杂表达。
# 说明：文件末尾还有一段被注释掉的 route_node 旧副本，仅作参考，不参与运行。
# =============================================================================
import re
from typing import Literal

from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage, SystemMessage

from app.agents.schemas import RouteResult
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


# 这段提示词是“分类器的说明”。5 个选项的边界写得越清楚，模型误判就越少。
SYSTEM_PROMPT = """
你是保险商城智能客服的意图识别节点，请判断用户消息应该交给哪个工作流。

intent只能从以下选项中选择：
- recommendation_plan：保险产品咨询、产品条款、保险推荐、方案管理和投保咨询
- claim：报案、理赔责任、理赔材料、理赔流程和理赔进度
- human_handoff：投诉、高风险问题或用户明确要求人工服务
- chitchat：与保险业务无关的普通聊天
- fallback：无法判断用户意图
""".strip()

class IntentRouter:

    def __init__(self) -> None:
        # 模型客户端在“对象创建时”就初始化。由于下面有模块级单例，
        # 这相当于“import 本模块时”就建好客户端，要求 settings 里的 Key 必须可用。
        model = init_chat_model(
            model=settings.llm.chat_model,
            model_provider="deepseek",
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )
        # with_structured_output：不是让模型自由写字，而是要求它按 RouteResult 的字段输出，
        # 框架会负责解析成 Python 对象（失败时抛出解析异常）。
        self.model = model.with_structured_output(RouteResult)

    async def route(
        self,
        message: str,
        context: str
    ) -> RouteResult | str:
        # 返回值有两种形态：
        #   - str：命中寒暄规则，直接就是要回复的内容；
        #   - RouteResult：模型分类结果（含 intent 和 reason）。
        # 1.简单寒暄优先使用规则处理
        social_intent = match_social_intent(message)
        if social_intent:
            # 规则命中就不调模型，省一次调用、也避免模型把“你好”误判成业务问题。
            return response_by_social_intent(social_intent)

        # 2.非寒暄消息，交给模型识别
        try:
            # 把“上一轮工作流 + 上一轮回复”作为历史上下文，和本轮消息一起给模型，
            # 目的是理解“那理赔呢？”这类省略句。
            result = await self.model.ainvoke(
                [
                    SystemMessage(content=SYSTEM_PROMPT),
                    HumanMessage(f"历史对话信息：{context}\n用户本轮消息：{message}\n"),
                ]
            )
            logger.info("模型意图识别完成", route_result=result)
            return result
        except Exception:
            # 分类失败（网络、解析、限流……）不应该让整个对话崩掉：
            # 兜底成 fallback，由主图的 fallback 节点给用户一句提示。
            logger.exception("模型意图识别失败")
            return RouteResult(
                intent="fallback",
                reason="模型意图识别失败",
            )

# 基于规则的识别是否为寒暄

# 寒暄类型枚举
SocialIntent = Literal["greeting", "thanks", "goodbye"]
# 寒暄的匹配规则
# 每个类型下是一组正则；注意下面用的是 fullmatch（整串必须完全匹配），
# 所以“你好，我想买保险”不会被当成纯寒暄，而会交给模型做业务分类。
SOCIAL_PATTERNS = {
    "greeting": (
        r"(你|您)?好(呀|啊|哦)?",
        r"嗨",
        r"哈喽",
        r"hello",
        r"hi",
        r"在吗",
    ),
    "thanks": (
        r"谢谢(你|您)?",
        r"多谢(你|您)?",
        r"感谢(你|您)?",
        r"辛苦了",
    ),
    "goodbye": (
        r"再见",
        r"拜拜",
        r"先这样",
        r"没事了",
    ),
}
# 寒暄的固定回复
# 固定话术而不是让模型自由发挥：更稳定、更快、也更可控。
SOCIAL_RESPONSES = {
    "greeting": "您好，我是您的保险顾问，可以帮您咨询产品、推荐方案或办理理赔。",
    "thanks": "不客气，后续有保险问题可以随时问我。",
    "goodbye": "好的，后续需要帮助时随时联系我。",
}

def normalize_message(message: str) -> str:
    """格式化消息，去掉无效字符"""

    # 去掉所有空白和常见中英文标点，并统一转小写，
    # 这样 "你好！"、" 你好。"、"HELLO!" 都能被同一条规则命中。
    return re.sub(r"[\s，。！？、,.!?~～]", "", message).lower()


def match_social_intent(message: str) -> SocialIntent | None:
    """基于规则匹配的路由"""

    normalized = normalize_message(message)
    # 按类型逐个尝试；any() 只要有一个正则整串匹配就命中。
    for intent, patterns in SOCIAL_PATTERNS.items():
        if any(re.fullmatch(pattern, normalized) for pattern in patterns):
            return intent
    # 都没命中 → None，表示“不是纯寒暄”，后面交给模型判断。
    return None

def response_by_social_intent(intent: SocialIntent):
    """根据规则识别出的意图返回固定回复"""

    # 用 .get 而不是 []：万一枚举加了新值却忘了补话术，这里会返回 None 而不是 KeyError；
    # 不过 route() 里用 `if social_intent` 只判断类型命中，若真返回 None 会继续往下走模型分支。
    return SOCIAL_RESPONSES.get(intent)


# 模块级单例：整个进程只建一个意图识别器（含模型客户端），避免每次请求重复初始化。
intent_router = IntentRouter()




# -----------------------------------------------------------------------------
# 以下整段是“旧版 route_node + find_previous_ai_message”的注释副本。
# 现在这两个函数已经移动到 app/agents/orchestrator.py，这里保留只为对照历史实现，
# 不参与任何运行逻辑。阅读时可以直接跳过。
# -----------------------------------------------------------------------------

# async def route_node(state:InsuranceAgentState)->Command[Intent]:
#     """意图识别节点，后续再完善"""
#     # 1.获取active_workflow，也就是上一轮会话的工作流
#     previous_workflow = state.get("active_workflow", "")
#     # 2.获取上轮AI消息
#     previous_ai_message = find_previous_ai_message(state['messages'])
#     # 3.拼接上下文
#     context = f"上轮对话工作流:{previous_workflow}\n上轮对话AI回复:{previous_ai_message}"
#     # 4.意图识别
#     result = await intent_router.route(state['messages'][-1].content, context)
#
#     # 4.1.返回str，说明是寒暄，直接返回固定回复，跳至END
#     if isinstance(result, str):
#         return Command(
#             update={
#                 "messages": [AIMessage(content=result)],
#                 "previous_workflow": previous_workflow,
#                 "active_workflow": "chitchat",
#             },
#             goto=END,
#         )
#
#     # 4.2.返回RouteResult，记录上轮工作流、本轮工作流
#     return Command(
#         update={
#             "previous_workflow": previous_workflow,
#             "active_workflow": result.intent
#         },
#         goto=result.intent,
#     )
#
#
# def find_previous_ai_message(messages: list[BaseMessage]) -> str:
#     """查找本轮用户消息之前最近一条可展示的AI回复"""
#
#     for message in reversed(messages[:-1]):
#         # 跳过非AIMessage
#         if not isinstance(message, AIMessage):
#             continue
#         # 跳过工具消息
#         if message.tool_calls:
#             continue
#         # 如果是正常AIMessage，直接返回
#         if message.text:
#             return message.text
#     # 如果是空消息
#     return ""
