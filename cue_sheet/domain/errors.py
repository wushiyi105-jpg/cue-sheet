"""可向用户解释的业务错误与并发冲突。"""
from __future__ import annotations


class DomainError(ValueError):
    """输入可纠正；页面回到表单并指出具体项。"""


class NotFound(LookupError):
    """对象不存在，页面返回 404。"""


class RevisionConflict(RuntimeError):
    """页面读取后对象已被修改；保留输入并让用户刷新后重试。"""

    def __init__(self, current: int) -> None:
        self.current = int(current)
        super().__init__(f"页面版本已过期，当前为 revision {self.current}。")
