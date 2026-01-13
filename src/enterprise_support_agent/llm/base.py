"""
LLM 抽象基类

定义多模态大语言模型的统一接口
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import base64


class MessageRole(str, Enum):
    """消息角色"""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass
class ImageData:
    """图片数据"""
    data: bytes  # 原始字节数据
    mime_type: str = "image/jpeg"  # MIME 类型
    
    @classmethod
    def from_base64(cls, b64_string: str, mime_type: str = "image/jpeg") -> "ImageData":
        """从 Base64 字符串创建"""
        return cls(data=base64.b64decode(b64_string), mime_type=mime_type)
    
    def to_base64(self) -> str:
        """转换为 Base64 字符串"""
        return base64.b64encode(self.data).decode("utf-8")


@dataclass
class Message:
    """对话消息"""
    role: MessageRole
    content: str
    images: list[ImageData] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "role": self.role.value,
            "content": self.content,
        }


class BaseLLM(ABC):
    """多模态 LLM 抽象基类"""
    
    def __init__(self, model: str, api_key: str):
        self.model = model
        self.api_key = api_key
    
    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> str:
        """
        发送多模态对话请求
        
        Args:
            messages: 对话消息列表（可包含图片）
            system_prompt: 系统提示词
            temperature: 温度参数
            max_tokens: 最大生成 token 数
            
        Returns:
            模型生成的回复文本
        """
        pass
    
    @abstractmethod
    async def chat_stream(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ):
        """
        流式对话请求
        
        Yields:
            逐步生成的文本片段
        """
        pass
    
    def _validate_messages(self, messages: list[Message]) -> None:
        """验证消息格式"""
        if not messages:
            raise ValueError("消息列表不能为空")
        
        for msg in messages:
            if not isinstance(msg, Message):
                raise TypeError(f"消息必须是 Message 类型，实际类型: {type(msg)}")
