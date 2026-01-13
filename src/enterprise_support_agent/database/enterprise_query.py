"""
Enterprise Database Query Module

Provides secure database query interface with support for Oracle, MySQL, PostgreSQL, etc.
"""

import re
from dataclasses import dataclass, field
from typing import Optional, Any
from contextlib import asynccontextmanager

try:
    import oracledb
    ORACLE_AVAILABLE = True
except ImportError:
    ORACLE_AVAILABLE = False


@dataclass
class QueryResult:
    """Query result container"""
    success: bool
    data: list[dict] = field(default_factory=list)
    row_count: int = 0
    columns: list[str] = field(default_factory=list)
    error: Optional[str] = None
    truncated: bool = False  # Whether result was truncated due to max rows limit


class EnterpriseDatabase:
    """
    Enterprise Database Secure Query Interface
    
    Security features:
    - Read-only connection
    - Table whitelist restrictions
    - Result row limit
    - Sensitive field masking
    
    Usage:
    1. Configure allowed tables in ALLOWED_TABLES
    2. Add sensitive column patterns to SENSITIVE_COLUMNS
    3. Initialize with your database credentials
    """
    
    # Allowed tables whitelist (customize for your enterprise database)
    # IMPORTANT: Replace these example table names with your actual database tables
    # This is a security feature to prevent unauthorized table access
    ALLOWED_TABLES = {
        # Example: Core business tables (REPLACE WITH YOUR ACTUAL TABLES)
        "clients", "transactions", "products", "orders",
        "invoices", "deliveries", "users", "audit_logs",
        # Add your actual table names here
        # "your_table_1", "your_table_2", etc.
    }
    
    # Sensitive columns that need masking
    SENSITIVE_COLUMNS = {
        "password", "pwd", "passwd", "secret", "token",
        "id_card", "idcard", "ssn", "social_security",
        "bank_account", "credit_card", "account_number",
        "phone", "mobile", "tel", "email",
    }
    
    # Forbidden SQL keywords (prevent data modification)
    FORBIDDEN_KEYWORDS = {
        "insert", "update", "delete", "drop", "truncate",
        "create", "alter", "grant", "revoke", "commit", "rollback",
    }
    
    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        database: str,
        max_rows: int = 100,
    ):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.max_rows = max_rows
        self._pool = None
    
    @property
    def dsn(self) -> str:
        """Generate Oracle DSN connection string"""
        return f"{self.host}:{self.port}/{self.database}"
    
    async def initialize(self) -> None:
        """Initialize connection pool (using thin mode, no Oracle Client required)"""
        if not ORACLE_AVAILABLE:
            raise RuntimeError("oracledb module not installed. Install with: pip install oracledb")
        
        # Use thin mode - no local Oracle client installation required
        # oracledb uses thin mode by default, no need to call init_oracle_client()
        
        self._pool = oracledb.create_pool_async(
            user=self.user,
            password=self.password,
            dsn=self.dsn,
            min=1,
            max=5,
        )
    
    async def close(self) -> None:
        """Close connection pool"""
        if self._pool:
            await self._pool.close()
            self._pool = None
    
    def validate_sql(self, sql: str) -> tuple[bool, Optional[str]]:
        """
        Validate SQL statement security
        
        Args:
            sql: SQL statement
            
        Returns:
            (is_safe, error_reason)
        """
        sql_lower = sql.lower().strip()
        
        # Check forbidden keywords
        for keyword in self.FORBIDDEN_KEYWORDS:
            # Use word boundary matching to avoid false positives
            if re.search(rf'\b{keyword}\b', sql_lower):
                return False, f"Forbidden keyword: {keyword.upper()}"
        
        # Must be a SELECT statement
        if not sql_lower.startswith("select"):
            return False, "Only SELECT queries are allowed"
        
        # Check if querying tables outside whitelist
        # Extract table names after FROM and JOIN using regex
        table_pattern = r'\b(?:from|join)\s+(\w+)'
        tables = re.findall(table_pattern, sql_lower)
        
        for table in tables:
            if table not in self.ALLOWED_TABLES:
                return False, f"Table '{table}' is not in the allowed list"
        
        return True, None
    
    def _mask_sensitive_data(self, row: dict) -> dict:
        """Mask sensitive fields"""
        masked = {}
        for key, value in row.items():
            key_lower = key.lower()
            if any(sens in key_lower for sens in self.SENSITIVE_COLUMNS):
                masked[key] = "[MASKED]"
            else:
                masked[key] = value
        return masked
    
    async def execute_query(self, sql: str) -> QueryResult:
        """
        Execute secure database query
        
        Args:
            sql: SQL query statement
            
        Returns:
            Query result
        """
        # Validate SQL security
        is_valid, error = self.validate_sql(sql)
        if not is_valid:
            return QueryResult(success=False, error=error)
        
        if not self._pool:
            return QueryResult(success=False, error="Database connection not initialized")
        
        try:
            async with self._pool.acquire() as connection:
                cursor = connection.cursor()
                
                # Limit returned rows
                limited_sql = f"SELECT * FROM ({sql}) WHERE ROWNUM <= {self.max_rows + 1}"
                
                await cursor.execute(limited_sql)
                
                # Get column names
                columns = [col[0] for col in cursor.description]
                
                # Fetch results
                rows = await cursor.fetchall()
                
                # Check if truncated
                truncated = len(rows) > self.max_rows
                if truncated:
                    rows = rows[:self.max_rows]
                
                # Convert to dict list and mask sensitive data
                data = []
                for row in rows:
                    row_dict = dict(zip(columns, row))
                    data.append(self._mask_sensitive_data(row_dict))
                
                return QueryResult(
                    success=True,
                    data=data,
                    row_count=len(data),
                    columns=columns,
                    truncated=truncated,
                )
                
        except Exception as e:
            return QueryResult(success=False, error=str(e))
    
    def format_result_for_display(self, result: QueryResult, max_display_rows: int = 10) -> str:
        """
        Format query result as readable text
        
        Args:
            result: Query result
            max_display_rows: Maximum rows to display
            
        Returns:
            Formatted text
        """
        if not result.success:
            return f"Query failed: {result.error}"
        
        if not result.data:
            return "No results found"
        
        lines = [f"Found {result.row_count} records"]
        
        if result.truncated:
            lines.append(f"(Results truncated, showing first {self.max_rows} rows)")
        
        lines.append("")
        
        # Display header
        lines.append(" | ".join(result.columns))
        lines.append("-" * 60)
        
        # Display data rows
        display_rows = result.data[:max_display_rows]
        for row in display_rows:
            values = [str(row.get(col, ""))[:20] for col in result.columns]
            lines.append(" | ".join(values))
        
        if len(result.data) > max_display_rows:
            lines.append(f"... {len(result.data) - max_display_rows} more records not shown")
        
        return "\n".join(lines)
