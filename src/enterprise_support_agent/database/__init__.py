"""
Database query module

Provides safe, read-only access to enterprise databases
"""

from .enterprise_query import EnterpriseDatabase, QueryResult

__all__ = ["EnterpriseDatabase", "QueryResult"]
