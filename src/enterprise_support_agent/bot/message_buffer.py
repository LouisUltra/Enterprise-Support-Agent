"""
消息聚合缓冲器

解决用户分多条发消息的问题，等待用户打完字后再处理
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Awaitable, Optional
from ..llm.base import ImageData


@dataclass
class BufferedMessage:
    """缓冲的消息"""
    content: str
    images: list[ImageData] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class UserBuffer:
    """单个用户的消息缓冲区"""
    user_id: str
    group_id: int
    messages: list[BufferedMessage] = field(default_factory=list)
    timer_task: Optional[asyncio.Task] = None
    
    def add_message(self, content: str, images: list[ImageData] | None = None) -> None:
        """添加消息到缓冲区"""
        self.messages.append(BufferedMessage(
            content=content,
            images=images or [],
        ))
    
    def get_combined_content(self) -> tuple[str, list[ImageData]]:
        """获取合并后的消息内容"""
        texts = [msg.content for msg in self.messages if msg.content.strip()]
        all_images = []
        for msg in self.messages:
            all_images.extend(msg.images)
        
        return "\n".join(texts), all_images
    
    def clear(self) -> None:
        """清空缓冲区"""
        self.messages.clear()
        if self.timer_task and not self.timer_task.done():
            self.timer_task.cancel()
        self.timer_task = None


# 消息处理回调类型
MessageHandler = Callable[[int, str, str, list[ImageData]], Awaitable[None]]


class MessageBuffer:
    """
    消息聚合缓冲器
    
    功能：
    - 收到消息后启动计时器
    - 计时期间收到同用户新消息则重置计时器
    - 计时结束后将所有消息合并，触发回调处理
    """
    
    def __init__(
        self,
        buffer_seconds: int = 45,
        on_message_ready: Optional[MessageHandler] = None,
    ):
        """
        Args:
            buffer_seconds: 缓冲等待时间（秒）
            on_message_ready: 消息就绪时的回调函数
        """
        self.buffer_seconds = buffer_seconds
        self.on_message_ready = on_message_ready
        
        # 用户缓冲区 key: f"{group_id}_{user_id}"
        self._buffers: dict[str, UserBuffer] = {}
    
    def _make_key(self, group_id: int, user_id: str) -> str:
        """生成缓冲区唯一标识"""
        return f"{group_id}_{user_id}"
    
    def _get_or_create_buffer(self, group_id: int, user_id: str) -> UserBuffer:
        """获取或创建用户缓冲区"""
        key = self._make_key(group_id, user_id)
        
        if key not in self._buffers:
            self._buffers[key] = UserBuffer(
                user_id=user_id,
                group_id=group_id,
            )
        
        return self._buffers[key]
    
    async def _timer_callback(self, group_id: int, user_id: str) -> None:
        """计时器到期回调"""
        key = self._make_key(group_id, user_id)
        buffer = self._buffers.get(key)
        
        if not buffer or not buffer.messages:
            return
        
        # 获取合并后的消息
        combined_content, combined_images = buffer.get_combined_content()
        
        # 清空缓冲区
        buffer.clear()
        del self._buffers[key]
        
        # 触发回调
        if self.on_message_ready and combined_content.strip():
            await self.on_message_ready(
                group_id,
                user_id,
                combined_content,
                combined_images,
            )
    
    async def add_message(
        self,
        group_id: int,
        user_id: str,
        content: str,
        images: list[ImageData] | None = None,
    ) -> None:
        """
        添加消息到缓冲区
        
        如果是新用户或计时器已到期，会启动新的计时器
        如果用户已有消息在缓冲，会重置计时器
        """
        buffer = self._get_or_create_buffer(group_id, user_id)
        
        # 添加消息
        buffer.add_message(content, images)
        
        # 取消现有计时器
        if buffer.timer_task and not buffer.timer_task.done():
            buffer.timer_task.cancel()
        
        # 启动新计时器
        async def delayed_callback():
            await asyncio.sleep(self.buffer_seconds)
            await self._timer_callback(group_id, user_id)
        
        buffer.timer_task = asyncio.create_task(delayed_callback())
    
    def get_pending_count(self) -> int:
        """获取正在等待的用户数量"""
        return len(self._buffers)
    
    async def flush_all(self) -> None:
        """立即处理所有缓冲的消息"""
        keys = list(self._buffers.keys())
        for key in keys:
            buffer = self._buffers.get(key)
            if buffer:
                if buffer.timer_task:
                    buffer.timer_task.cancel()
                await self._timer_callback(buffer.group_id, buffer.user_id)
    
    def cancel_user_buffer(self, group_id: int, user_id: str) -> bool:
        """取消指定用户的缓冲（不触发回调）"""
        key = self._make_key(group_id, user_id)
        buffer = self._buffers.get(key)
        
        if buffer:
            buffer.clear()
            del self._buffers[key]
            return True
        
        return False
