"""
用户会话管理

为每个用户维护独立的对话上下文，支持追问和历史保持
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional
from ..llm.base import Message, MessageRole, ImageData


@dataclass
class UserSession:
    """单个用户的对话上下文"""
    
    user_id: str  # 用户 QQ 号
    group_id: int  # 所在群号
    messages: list[Message] = field(default_factory=list)  # 对话历史
    created_at: datetime = field(default_factory=datetime.now)
    last_active: datetime = field(default_factory=datetime.now)
    
    # 用户信息缓存（用于追问时的上下文）
    user_info: dict = field(default_factory=dict)
    
    def add_user_message(self, content: str, images: list[ImageData] | None = None) -> None:
        """添加用户消息"""
        self.messages.append(Message(
            role=MessageRole.USER,
            content=content,
            images=images or [],
        ))
        self.last_active = datetime.now()
    
    def add_assistant_message(self, content: str) -> None:
        """添加助手回复"""
        self.messages.append(Message(
            role=MessageRole.ASSISTANT,
            content=content,
        ))
        self.last_active = datetime.now()
    
    def get_context_messages(self, max_messages: int = 20) -> list[Message]:
        """
        获取上下文消息
        
        Args:
            max_messages: 最大消息数量，避免上下文过长
            
        Returns:
            最近的对话消息列表
        """
        return self.messages[-max_messages:]
    
    def is_expired(self, timeout_minutes: int) -> bool:
        """检查会话是否已过期"""
        return datetime.now() - self.last_active > timedelta(minutes=timeout_minutes)
    
    def clear_history(self) -> None:
        """清空对话历史"""
        self.messages.clear()
        self.last_active = datetime.now()


class SessionManager:
    """
    用户会话管理器
    
    功能：
    - 为每个用户维护独立的上下文
    - 支持跨群隔离（同一用户在不同群有不同上下文）
    - 持久化存储到 SQLite
    - 自动清理过期会话
    """
    
    def __init__(
        self,
        timeout_minutes: int = 30,
        storage: Optional["SessionStorage"] = None,
    ):
        self.timeout_minutes = timeout_minutes
        self._sessions: dict[str, UserSession] = {}  # key: f"{group_id}_{user_id}"
        self._cleanup_task: Optional[asyncio.Task] = None
        self._storage = storage  # 持久化存储（可选）
    
    def set_storage(self, storage: "SessionStorage") -> None:
        """设置持久化存储"""
        self._storage = storage
    
    def _make_key(self, group_id: int, user_id: str) -> str:
        """生成会话唯一标识"""
        return f"{group_id}_{user_id}"
    
    def get_session(
        self,
        group_id: int,
        user_id: str,
        user_nickname: str = "",
    ) -> UserSession:
        """
        获取或创建用户会话
        
        Args:
            group_id: QQ 群号
            user_id: 用户 QQ 号
            user_nickname: 用户昵称（用于持久化）
            
        Returns:
            用户会话对象
        """
        key = self._make_key(group_id, user_id)
        
        # 检查内存缓存
        if key in self._sessions:
            session = self._sessions[key]
            # 如果会话已过期，清空历史重新开始
            if session.is_expired(self.timeout_minutes):
                session.clear_history()
            return session
        
        # 尝试从持久化存储加载
        session = UserSession(user_id=user_id, group_id=group_id)
        
        if self._storage:
            try:
                messages = self._storage.get_session_messages(group_id, user_id, max_messages=20)
                for msg in messages:
                    role = MessageRole.USER if msg['role'] == 'user' else MessageRole.ASSISTANT
                    session.messages.append(Message(role=role, content=msg['content']))
                
                if messages:
                    from nonebot.log import logger
                    logger.info(f"[会话] 从存储加载 {len(messages)} 条历史消息: 群{group_id} 用户{user_id}")
            except Exception as e:
                from nonebot.log import logger
                logger.warning(f"[会话] 加载历史消息失败: {e}")
        
        self._sessions[key] = session
        return session
    
    def add_user_message(
        self,
        group_id: int,
        user_id: str,
        content: str,
        user_nickname: str = "",
        images: list[ImageData] | None = None,
    ) -> None:
        """添加用户消息（同时持久化）"""
        session = self.get_session(group_id, user_id, user_nickname)
        session.add_user_message(content, images)
        
        # 持久化
        if self._storage:
            try:
                session_id = self._storage.get_or_create_session(group_id, user_id, user_nickname)
                self._storage.add_message(session_id, "user", content)
            except Exception as e:
                from nonebot.log import logger
                logger.warning(f"[会话] 持久化用户消息失败: {e}")
    
    def add_assistant_message(
        self,
        group_id: int,
        user_id: str,
        content: str,
    ) -> None:
        """添加助手回复（同时持久化）"""
        session = self.get_session(group_id, user_id)
        session.add_assistant_message(content)
        
        # 持久化
        if self._storage:
            try:
                session_id = self._storage.get_or_create_session(group_id, user_id)
                self._storage.add_message(session_id, "assistant", content)
            except Exception as e:
                from nonebot.log import logger
                logger.warning(f"[会话] 持久化助手消息失败: {e}")
    
    def remove_session(self, group_id: int, user_id: str) -> bool:
        """
        移除用户会话
        
        Returns:
            是否成功移除
        """
        key = self._make_key(group_id, user_id)
        if key in self._sessions:
            del self._sessions[key]
            return True
        return False
    
    def cleanup_expired(self) -> int:
        """
        清理所有过期会话
        
        Returns:
            清理的会话数量
        """
        expired_keys = [
            key for key, session in self._sessions.items()
            if session.is_expired(self.timeout_minutes)
        ]
        
        for key in expired_keys:
            del self._sessions[key]
        
        return len(expired_keys)
    
    async def start_cleanup_loop(self, interval_minutes: int = 5) -> None:
        """启动定期清理任务"""
        async def cleanup_loop():
            while True:
                await asyncio.sleep(interval_minutes * 60)
                self.cleanup_expired()
        
        self._cleanup_task = asyncio.create_task(cleanup_loop())
    
    def stop_cleanup_loop(self) -> None:
        """停止定期清理任务"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            self._cleanup_task = None
    
    def get_active_sessions_count(self) -> int:
        """获取活跃会话数量"""
        return len(self._sessions)
    
    def get_group_sessions(self, group_id: int) -> list[UserSession]:
        """获取指定群的所有会话"""
        return [
            session for session in self._sessions.values()
            if session.group_id == group_id
        ]
