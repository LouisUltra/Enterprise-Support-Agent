"""
用户上下文管理模块

管理每个用户的独立对话上下文和待处理的人工查询
"""

from .session import UserSession, SessionManager
from .pending_queries import PendingQuery, PendingQueryManager, QueryStatus

__all__ = [
    "UserSession",
    "SessionManager",
    "PendingQuery",
    "PendingQueryManager",
    "QueryStatus",
]
