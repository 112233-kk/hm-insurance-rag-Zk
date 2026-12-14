# =============================================================================
# 文件职责：智能体层的“共享数据契约”——意图取值、路由结果、主图状态。
# 链路位置：被 orchestrator / intent_router / 各子 Agent / chitchat 共同引用，
#           决定“状态里能放什么字段、意图只能是哪几种”。
# 对外提供：Intent、RouteResult、InsuranceAgentState。
# =============================================================================
from dataclasses import dataclass
from typing import Literal

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

# 路由意图常量
# Literal 表示“值只能是这几个字符串之一”。它有两个作用：
#   1) 给人和编辑器提示；
#   2) 这些字符串同时被当作 LangGraph 的“节点名”，所以新增意图时
#      必须同时在 orchestrator 里 add_node，否则 goto 会找不到节点。
Intent = Literal[
    "chitchat",
    "recommendation_plan",
    "claim",
    "human_handoff",
    "fallback",
]


class RouteResult(BaseModel):
    """意图识别结果"""

    # Field(description=...) 不只是文档：使用 with_structured_output 时，
    # 这些描述会进入模型的“字段说明”，帮助它正确填写。
    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")


class InsuranceAgentState(MessagesState):
    """保险顾问主Graph状态"""

    # MessagesState 是 LangGraph 预置状态：已经包含 messages 字段，
    # 并且带有一个 reducer——节点返回的新消息会“追加”到历史，而不是覆盖。
    # 下面两个字段是我们自己加的“滚动记录”：
    #   active_workflow  本轮走的工作流
    #   previous_workflow 上一轮走的工作流（下一轮开始时由 route_node 滚动更新）
    # 注意：类型上它们是必填的，但第一轮时还没有值；
    # 所以 route_node 里用 state.get(..., "") 读取，而不是直接 state["..."]。
    previous_workflow: Intent
    active_workflow: Intent
