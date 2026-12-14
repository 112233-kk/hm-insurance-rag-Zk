# 安心保 · 保险 RAG

保险商城与智能顾问项目。React 页面把会话消息发给 FastAPI，LangGraph 按意图分流，推荐和理赔工作流可查询产品以及保险条款，回复通过 SSE 返回。

![安心保架构图](docs/architecture.png)

## 运行截图

![安心保 React 顾问界面运行截图](docs/run.png)

截图来自 `frontend/` 的 React 顾问界面，使用模拟 SSE 响应和虚构条款，展示发送问题、渲染回复和查看条款来源。真实后端与模型联调需要按下文配置服务。

## 30 秒体验

在浏览器打开独立的 [离线演示](demo/index.html)，运行默认问题，查看「理赔」路由、按关键词命中的子段和对应父段。输入「是否包含海外救援」可以体验无证据分支。离线演示无需安装依赖或配置模型密钥。

## 源码导航

| 目录 | 内容 | 阅读入口 |
| --- | --- | --- |
| `frontend/` | React 商品与对话界面 | `src/` |
| `agent-service/app/agents/` | 意图路由、推荐与理赔工具 | `orchestrator.py`、`intent_router.py`、`tools.py` |
| `agent-service/app/rag/` | 文档入库与在线检索 | `pipeline.py`、`retriever.py` |
| `agent-service/app/modules/chat/` | SSE 请求与事件封装 | `router_sse.py`、`service_sse.py` |
| `deploy/` | 本地依赖服务相关文件 | `postgres/init/` |

## 项目实现

- 离线链路把 PDF 解析为文本，建立父子块，子块写入 Milvus，父块保存在 PostgreSQL。
- 在线链路按产品筛选，通过 Milvus 的稠密向量和 BM25 稀疏向量混合召回子块，由 Milvus 服务端调用百炼 `gte-rerank-v2` 重排候选，再到 PostgreSQL 回查父块原文。
- LangGraph 主图根据意图分配产品咨询与推荐、理赔咨询和闲聊等流程。理赔分支提供流程和材料咨询，人工转接为占位节点。
- LangGraph 的 Postgres Checkpointer 保存按会话隔离的图状态。对话响应以 SSE 推送给前端。

## 完整链路联调

Python 依赖由 `agent-service/pyproject.toml` 与 `uv.lock` 定义，前端依赖由 `frontend/package-lock.json` 锁定。

1. 按原项目环境启动 PostgreSQL 和 Milvus。用 `deploy/postgres/init/` 的结构脚本建立表，并写入已授权的测试产品数据。
2. 在 `agent-service/` 内根据 `app/core/config.py` 配置数据库、对话模型、Embedding 与重排。导入外部 PDF 前配置 MinerU，再使用 `scripts/ingest_rag.py` 导入有权限的测试文档。
3. 在 `agent-service/` 运行 `uv sync --locked` 与 `uv run uvicorn app.main:app --port 8001`。在 `frontend/` 运行 `npm ci` 与 `npm run dev`，按需设定 API 地址。

仓库整理自本地项目工作副本，环境凭据、真实保险资料、个人数据、Notebook 与生成文件由原环境管理。
