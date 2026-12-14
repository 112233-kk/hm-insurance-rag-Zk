# =============================================================================
# 文件职责：把环境变量（.env）收敛成一个分组的 `settings` 对象。
# 链路位置：几乎被所有模块 import——数据库地址、模型 Key、Milvus 地址、日志级别都从这里来。
# 对外提供：模块级单例 `settings`，包含 app / db / llm / logging / rag 五组配置。
# =============================================================================
from pathlib import Path

from pydantic import Field, computed_field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# 以当前文件为基准，找向上2级的父目录，也就是项目的根目录
# 说明：当前文件在 app/core/config.py，parents[0]=app/core，parents[1]=app，parents[2]=agent-service。
# 所以这里实际拿到的是 agent-service 目录，.env 就放在它下面。
APP_ROOT = Path(__file__).resolve().parents[2]

class EnvSettings(BaseSettings):
    """公共settings，配置.env文件位置"""
    # 每个子配置类都继承它，于是大家读取的是同一个 .env 文件；
    # extra="ignore" 表示 .env 里出现本类没声明的变量也不会报错（方便不同模块各取所需）。
    model_config = SettingsConfigDict(
        env_file=(APP_ROOT / ".env",),
        env_file_encoding="utf-8",
        extra="ignore",  # settings中未定义的字段被忽略
    )

class AppSettings(EnvSettings):
    """应用相关设置"""
    # alias 指定“对应 .env 里的哪个变量名”，字段名本身只是代码里的叫法。
    # name 没有默认值：.env 里缺 APP_NAME 时启动就会报校验错误（属于有意为之的“必填项”）。
    name: str = Field(alias="APP_NAME")
    host: str = Field(alias="APP_HOST", default="127.0.0.1")
    port: int = Field(alias="APP_PORT", default=8001)
    debug: bool = Field(alias="APP_DEBUG", default=True, description="是否开启FastAPI的DEBUG模式")

class DatabaseSettings(EnvSettings):
    """数据库相关设置"""
    host: str = Field(alias="DB_HOST", default="localhost")
    port: int = Field(alias="DB_PORT", default=5432)
    name: str = Field(alias="DB_NAME", default="insurance")
    user: str = Field(alias="DB_USER", default="insurance")
    password: str = Field(alias="DB_PASSWORD", default="")

    # echo=True 会把每条 SQL 打到日志里，调试时很有用，生产环境通常关掉。
    echo: bool = Field(alias="DB_ECHO", default=False)
    # 连接池参数：pool_size 是常驻连接数，max_overflow 是临时加开的数量，
    # pool_timeout 是排队等连接的最长时间，pool_recycle 让连接“定期换新”避免被数据库断开。
    pool_size: int = Field(alias="DB_POOL_SIZE", default=5)
    max_overflow: int = Field(alias="DB_MAX_OVERFLOW", default=10)
    pool_timeout: int = Field(alias="DB_POOL_TIMEOUT", default=30)
    pool_recycle: int = Field(alias="DB_POOL_RECYCLE", default=1800)


    def build_url(self, scheme: str) -> str:
        # 用 PostgresDsn 拼 URL 而不是手写 f-string，好处是用户名/密码里的特殊字符会被正确转义。
        # scheme 决定“用哪种驱动”：异步 ORM 用 postgresql+asyncpg，LangGraph 检查点用 postgresql。
        return PostgresDsn.build(
            scheme=scheme,
            host=self.host,
            port=self.port,
            username=self.user,
            password=self.password,
            path=self.name,
        ).encoded_string()

    @computed_field
    @property
    def url(self) -> str:
        # 只读的“计算属性”：每次访问 settings.db.url 时现算，不占配置字段。
        # @computed_field 让它还能被 Pydantic 序列化（比如输出配置时不丢字段）。
        return self.build_url("postgresql+asyncpg")

    @computed_field
    @property
    def checkpoint_url(self) -> str:
        # 检查点用的是 psycopg（同步风格的 DSN，但由异步连接池使用），所以不带 +asyncpg。
        return self.build_url("postgresql")
class LLMSettings(EnvSettings):
    """模型相关配置"""
    # api_key 必填：没有 Key 就无法创建模型客户端。
    api_key: str = Field(alias="DEEPSEEK_API_KEY")
    chat_model: str = Field(alias="CHAT_MODEL", default="deepseek-v4-flash")

class LoggingSettings(EnvSettings):
    """日志相关配置"""
    level: str = Field(alias="LOGGING_LEVEL", default="INFO") # 可选值：DEBUG、INFO、WARNING、ERROR、CRITICAL
class RAGSettings(EnvSettings):
    """RAG相关配置"""
    # MinerU 的 Token 也没有默认值：缺少时 Settings 初始化失败（即使不做入库也会卡在启动）。
    mineru_token: str = Field(alias="MINERU_TOKEN")
    milvus_host: str = Field(alias="MILVUS_HOST", default="127.0.0.1")
    milvus_port: int = Field(alias="MILVUS_PORT", default=19530)

    @computed_field
    @property
    def milvus_url(self) -> str:
        return f"http://{self.milvus_host}:{self.milvus_port}"

class Settings(BaseSettings):
    # 顶层容器：把五组配置组合在一起，业务代码统一用 settings.llm / settings.db 这种写法。
    # default_factory 表示“每次创建 Settings 时各自实例化一次子配置”。
    app: AppSettings = Field(default_factory=AppSettings)
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    rag: RAGSettings = Field(default_factory=RAGSettings)
# 项目启动直接初始化
# 注意：这是“导入时执行”，也就是说只要 import 了 config，就会立刻读取 .env 并校验；
# 好处是配置错误在启动阶段就暴露，而不是等到第一次请求才报错。
settings = Settings()
