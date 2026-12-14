# =============================================================================
# 文件职责：定义“业务异常基类”，让下层的错误能带上 HTTP 状态码和业务错误码。
# 链路位置：service / repository 抛出它的子类 → app/main.py 的统一异常处理器接住 → 转成 JSON。
# 对外提供：ApplicationError（含 status_code / code / message 三个类属性）。
# =============================================================================
class ApplicationError(Exception):
    """应用业务异常基类"""

    # 这三个是“类属性”而不是实例属性，子类可以覆盖它们来定制不同错误。
    # 之所以给默认值：子类只改 needed 的部分即可，例如只改 code 和 message。
    status_code: int = 500                # 默认状态码
    code: str = "APPLICATION_ERROR"       # 默认异常code
    message: str = "服务器内部错误"  
