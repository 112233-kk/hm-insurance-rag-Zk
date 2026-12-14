# =============================================================================
# 文件职责：所有数据库表模型的“公共地基”（ORM 基类 + 时间戳混入类）。
# 链路位置：被 product / chat_thread / rag 的 models.py 继承，不直接被请求使用。
# 对外提供：Base（声明式基类）、CreateAtMixin、UpdateAtMixin。
# =============================================================================
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from datetime import datetime
from sqlalchemy import DateTime, func

# SQLAlchemy的基类，所有数据库表模型都必须继承
# 大白话：继承 Base 的类，SQLAlchemy 会自动把它当成一张表来管理。
class Base(DeclarativeBase):
    def __repr__(self) -> str:
        """通用的repr函数，用于控制台输出对象信息"""
        # 打印 ORM 对象时（比如调试器里），默认只会显示内存地址，看不出内容；
        # 这里重写 __repr__，把字段名和值拼成可读字符串。
        cls_name = self.__class__.__name__
        attrs = {}
        # vars(self) 拿到对象的所有属性，其中以下划线开头的（如 _sa_instance_state）
        # 是 SQLAlchemy 的内部状态，不属于业务字段，所以跳过。
        for key, val in vars(self).items():
            if key.startswith("_"):
                continue
            # datetime 默认的字符串形式带微秒和时区，这里统一格式，打印更清爽。
            if isinstance(val, datetime):
                attrs[key] = val.strftime("%Y-%m-%d %H:%M:%S")
            else:
                attrs[key] = val
        return f"{cls_name}({attrs})"

# 通用的时间戳【混入类】，这样其它数据模型不用重复定义时间相关字段
# “混入类（Mixin）”就是只提供几个字段、不单独建表的小类，被谁继承，字段就并进谁的表。
class CreateAtMixin:
    # func.now() 会让数据库在插入时自动生成服务器时间（如 PostgreSQL 的 NOW()）
    # 用 server_default 而不是 Python 默认值，好处是时间以数据库服务器为准，多实例部署也不会错乱。
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class UpdateAtMixin:
    # onupdate=func.now() 会在每次数据行被 UPDATE 时，由 SQLAlchemy 自动更新该字段
    # 注意：这是 ORM 层行为——用原生 SQL 直接改行时不会自动更新 updated_at。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )
