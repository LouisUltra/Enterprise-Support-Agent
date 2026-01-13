"""
会话持久化存储

使用 SQLite 存储会话历史，支持按空间滚动清理
"""

import sqlite3
import os
from pathlib import Path
from datetime import datetime
from typing import Optional
from dataclasses import dataclass

from nonebot.log import logger


@dataclass
class StoredMessage:
    """存储的消息"""
    id: int
    session_id: int
    role: str
    content: str
    created_at: datetime


class SessionStorage:
    """
    会话持久化存储管理器
    
    功能：
    - SQLite 存储会话和消息
    - 按空间限制滚动清理
    - 支持按群/用户删除
    """
    
    def __init__(self, db_path: Path, max_size_gb: float = 5.0):
        self.db_path = db_path
        self.max_size_bytes = int(max_size_gb * 1024 * 1024 * 1024)
        
        # 确保目录存在
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 初始化数据库
        self._init_db()
    
    def _get_connection(self) -> sqlite3.Connection:
        """获取数据库连接"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        # 启用外键约束
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    
    def _init_db(self) -> None:
        """初始化数据库表"""
        with self._get_connection() as conn:
            conn.executescript("""
                -- 会话表
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    group_id INTEGER NOT NULL,
                    user_id TEXT NOT NULL,
                    user_nickname TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(group_id, user_id)
                );
                
                -- 消息表
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );
                
                -- 索引
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
                CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);
                CREATE INDEX IF NOT EXISTS idx_sessions_group ON sessions(group_id);
            """)
            logger.info(f"[会话存储] 数据库初始化完成: {self.db_path}")
    
    def get_or_create_session(self, group_id: int, user_id: str, user_nickname: str = "") -> int:
        """获取或创建会话，返回 session_id"""
        with self._get_connection() as conn:
            # 尝试获取现有会话
            cursor = conn.execute(
                "SELECT id FROM sessions WHERE group_id = ? AND user_id = ?",
                (group_id, user_id)
            )
            row = cursor.fetchone()
            
            if row:
                # 更新最后活跃时间
                conn.execute(
                    "UPDATE sessions SET last_active = CURRENT_TIMESTAMP, user_nickname = ? WHERE id = ?",
                    (user_nickname, row['id'])
                )
                return row['id']
            
            # 创建新会话
            cursor = conn.execute(
                "INSERT INTO sessions (group_id, user_id, user_nickname) VALUES (?, ?, ?)",
                (group_id, user_id, user_nickname)
            )
            return cursor.lastrowid
    
    def add_message(self, session_id: int, role: str, content: str) -> int:
        """添加消息，返回消息 ID"""
        with self._get_connection() as conn:
            # 更新会话最后活跃时间
            conn.execute(
                "UPDATE sessions SET last_active = CURRENT_TIMESTAMP WHERE id = ?",
                (session_id,)
            )
            
            # 插入消息
            cursor = conn.execute(
                "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content)
            )
            
            # 检查是否需要清理
            self._check_and_cleanup()
            
            return cursor.lastrowid
    
    def get_session_messages(self, group_id: int, user_id: str, max_messages: int = 20) -> list[dict]:
        """获取会话的最近消息"""
        with self._get_connection() as conn:
            cursor = conn.execute("""
                SELECT m.role, m.content, m.created_at
                FROM messages m
                JOIN sessions s ON m.session_id = s.id
                WHERE s.group_id = ? AND s.user_id = ?
                ORDER BY m.created_at DESC
                LIMIT ?
            """, (group_id, user_id, max_messages))
            
            rows = cursor.fetchall()
            # 反转顺序（因为查询是 DESC）
            return [
                {"role": row['role'], "content": row['content'], "created_at": row['created_at']}
                for row in reversed(rows)
            ]
    
    def delete_group_sessions(self, group_id: int) -> int:
        """删除指定群的所有会话，返回删除的会话数"""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) as cnt FROM sessions WHERE group_id = ?",
                (group_id,)
            )
            count = cursor.fetchone()['cnt']
            
            conn.execute("DELETE FROM sessions WHERE group_id = ?", (group_id,))
            logger.info(f"[会话存储] 已删除群 {group_id} 的 {count} 个会话")
            return count
    
    def delete_user_session(self, group_id: int, user_id: str) -> bool:
        """删除指定用户的会话，返回是否成功"""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "DELETE FROM sessions WHERE group_id = ? AND user_id = ?",
                (group_id, user_id)
            )
            deleted = cursor.rowcount > 0
            if deleted:
                logger.info(f"[会话存储] 已删除用户会话: 群 {group_id}, 用户 {user_id}")
            return deleted
    
    def get_db_size(self) -> int:
        """获取数据库文件大小（字节）"""
        if self.db_path.exists():
            return os.path.getsize(self.db_path)
        return 0
    
    def get_db_size_mb(self) -> float:
        """获取数据库文件大小（MB）"""
        return self.get_db_size() / (1024 * 1024)
    
    def _check_and_cleanup(self) -> None:
        """检查是否超过空间限制，如需要则清理"""
        current_size = self.get_db_size()
        if current_size <= self.max_size_bytes:
            return
        
        # 需要清理的字节数（清理到 90% 容量）
        target_size = int(self.max_size_bytes * 0.9)
        bytes_to_free = current_size - target_size
        
        logger.info(f"[会话存储] 数据库 {current_size / 1024 / 1024:.1f}MB 超过限制，开始清理...")
        
        self._cleanup_oldest_messages(bytes_to_free)
    
    def _cleanup_oldest_messages(self, bytes_to_free: int) -> None:
        """删除最旧的消息以释放空间"""
        with self._get_connection() as conn:
            # 估算每条消息平均大小（假设 500 字节）
            estimated_msg_size = 500
            msgs_to_delete = max(100, bytes_to_free // estimated_msg_size)
            
            # 删除最旧的消息
            conn.execute(f"""
                DELETE FROM messages WHERE id IN (
                    SELECT id FROM messages ORDER BY created_at ASC LIMIT {msgs_to_delete}
                )
            """)
            
            # 删除没有消息的空会话
            conn.execute("""
                DELETE FROM sessions WHERE id NOT IN (
                    SELECT DISTINCT session_id FROM messages
                )
            """)
            
            # 压缩数据库
            conn.execute("VACUUM")
            
            new_size = self.get_db_size()
            logger.info(f"[会话存储] 清理完成，当前大小: {new_size / 1024 / 1024:.1f}MB")
    
    def get_stats(self) -> dict:
        """获取存储统计信息"""
        with self._get_connection() as conn:
            sessions_count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            messages_count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            
            return {
                "sessions_count": sessions_count,
                "messages_count": messages_count,
                "db_size_mb": self.get_db_size_mb(),
                "max_size_mb": self.max_size_bytes / (1024 * 1024),
            }
