# =============================================================================
# 文件职责：保险顾问“主图”的装配与路由（意图分诊台 + 各子工作流的接线）。
# 链路位置：应用启动时 init_insurance_orchestrator() 编译出主图 → 挂在 app.state.agent →
#           每次对话由 ChatService 调 astream_events 执行。
# 对外提供：init_insurance_orchestrator(checkpointer)（返回编译好的 CompiledStateGraph）。
# 详细逐行讲解见 docs/annotated/orchestrator_annotated.py（本文件保持原逻辑，仅补充注释）。
# =============================================================================
#定义节点
from app.agents.chitchat import init_chitchat_agent
from langchain_core.messages import AIMessage, BaseMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.agents.claim import init_claim_agent
from app.agents.insurance_advisor import init_insurance_agent
from app.agents.intent_router import intent_router
from app.agents.schemas import InsuranceAgentState, Intent


# `-> Command[Intent]`：这个节点不只更新状态，还用 Command.goto 指定下一步去哪。
# async：等模型做意图识别时不阻塞事件循环，其他请求仍能被处理。
async def route_node(state:InsuranceAgentState)->Command[Intent]:
    """意图识别节点，后续再完善"""
    # 1.获取active_workflow，也就是上一轮会话的工作流
    # 用 .get 兜底：会话第一轮时该字段还不存在，直接 state["active_workflow"] 会 KeyError。
    previous_workflow = state.get("active_workflow", "")
    # 2.获取上轮AI消息
    # 传入完整消息列表，助手函数内部会排除最后一条（本轮用户消息）。
    previous_ai_message = find_previous_ai_message(state['messages'])
    # 3.拼接上下文
    # 目的是让模型能理解“那理赔呢？”这类依赖上一轮的省略表达。
    context = f"上轮对话工作流:{previous_workflow}\n上轮对话AI回复:{previous_ai_message}"
    # 4.意图识别
    # route() 可能返回 str（命中寒暄规则）或 RouteResult（模型分类结果）。
    result = await intent_router.route(state['messages'][-1].content, context)

    # 4.1.返回str，说明是寒暄，直接返回固定回复，跳至END
    if isinstance(result, str):
        return Command(
            # update：只覆盖这几个字段，messages 会被追加而不是替换。
            update={
                "messages": [AIMessage(content=result)],
                "previous_workflow": previous_workflow,
                # 规则直出没有进入闲聊子图；标记成 chitchat 是为了让下一轮的
                # 闲聊计数逻辑认为“上一轮属于闲聊”，从而不清零计数。
                "active_workflow": "chitchat",
            },
            # 不再走子图，本轮直接结束。
            goto=END,
        )

    # 4.2.返回RouteResult，记录上轮工作流、本轮工作流
    return Command(
        update={
            # “滚动记录”：本轮结束时，把本轮工作流留作下一轮的 previous_workflow。
            "previous_workflow": previous_workflow,
            "active_workflow": result.intent
        },
        # 节点名与 Intent 字符串一一对应，所以可以按名字直接跳转，不用写 if/elif。
        goto=result.intent,
    )


def find_previous_ai_message(messages: list[BaseMessage]) -> str:
    """查找本轮用户消息之前最近一条可展示的AI回复"""

    # messages[:-1] 排除本轮用户消息；reversed 从最近往前找。
    for message in reversed(messages[:-1]):
        # 跳过非AIMessage
        if not isinstance(message, AIMessage):
            continue
        # 跳过工具消息
        # 带 tool_calls 的 AIMessage 是“我要调工具”的中间步骤，不是给用户看的最终回复。
        if message.tool_calls:
            continue
        # 如果是正常AIMessage，直接返回
        # .text 会自动从字符串/分块 content 中抽取纯文本。
        if message.text:
            return message.text
    # 如果是空消息
    return ""



# 占位节点：返回 dict 表示“只更新状态”，去向由下面固定的边决定（→ END）。
async def human_handoff_node(state:InsuranceAgentState):
    return {"messages":[AIMessage("我是人工节点,功能未实现")]}

async def fallback_node(state:InsuranceAgentState):
    return {"messages":[AIMessage("意图识别失败,请重新输入")]}

# 二、定义主Graph
# async 是因为要 await 子智能体的异步初始化；整张图只在应用启动时编译一次。
async def init_insurance_orchestrator(
    # 由 infra/checkpointer.py 创建；传进 compile 后，多轮记忆才会自动读写。
    checkpointer: AsyncPostgresSaver,
):
    """初始化保险顾问主Graph"""

    # StateGraph(状态类型)：声明这张图的状态结构。
    builder = StateGraph(InsuranceAgentState, )
    # 注册节点。除 "route" 外，其余 5 个名字必须与 Intent 的 5 个取值完全一致，
    # 否则 route_node 的 goto 会找不到目标。
    # chitchat 是编译好的子图；recommendation_plan / claim 是 create_agent 产出的智能体，
    # 它们都可以直接作为节点运行。
    builder.add_node("route", route_node)
    builder.add_node("chitchat", init_chitchat_agent())
    builder.add_node("recommendation_plan", await init_insurance_agent())
    builder.add_node("claim", await init_claim_agent())
    builder.add_node("human_handoff", human_handoff_node)
    builder.add_node("fallback", fallback_node)

    # START 是虚拟入口：图一启动先到 route 分诊。
    builder.add_edge(START, "route")
    # route 没有在这里配固定边，因为它用 Command(goto=...) 自己决定去向；
    # 其余子工作流执行完都统一结束本轮。
    builder.add_edge("chitchat", END)
    builder.add_edge("recommendation_plan", END)
    builder.add_edge("claim", END)
    builder.add_edge("human_handoff", END)
    builder.add_edge("fallback", END)

    # compile 把“图纸”变成可执行对象；checkpointer 决定对话历史存在哪里。
    return builder.compile(checkpointer=checkpointer)
