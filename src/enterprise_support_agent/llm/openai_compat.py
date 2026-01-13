"""
OpenAI 兼容 LLM 实现

支持 OpenAI API 以及兼容 OpenAI 格式的第三方 API
（如通义千问、智谱、Moonshot 等）
"""

from typing import Optional, AsyncGenerator
import base64
from openai import AsyncOpenAI

from .base import BaseLLM, Message, MessageRole


class OpenAICompatLLM(BaseLLM):
    """OpenAI 兼容的多模态模型"""
    
    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: str = "",
        base_url: str = "https://api.openai.com/v1",
    ):
        super().__init__(model, api_key)
        self.base_url = base_url
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )
    
    def _build_content(self, message: Message) -> list[dict]:
        """
        构建 OpenAI 格式的消息内容
        
        OpenAI 的多模态格式：
        [
            {"type": "text", "text": "..."},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}
        ]
        """
        content = []
        
        # 添加文本内容
        if message.content:
            content.append({
                "type": "text",
                "text": message.content,
            })
        
        # 添加图片内容
        for image in message.images:
            b64_data = base64.b64encode(image.data).decode("utf-8")
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:{image.mime_type};base64,{b64_data}",
                },
            })
        
        return content
    
    def _build_messages(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
    ) -> list[dict]:
        """构建 OpenAI 格式的消息列表"""
        result = []
        
        # 添加系统提示词
        if system_prompt:
            result.append({
                "role": "system",
                "content": system_prompt,
            })
        
        # 添加对话消息
        for msg in messages:
            if msg.images:
                # 多模态消息
                result.append({
                    "role": msg.role.value,
                    "content": self._build_content(msg),
                })
            else:
                # 纯文本消息
                result.append({
                    "role": msg.role.value,
                    "content": msg.content,
                })
        
        return result
    
    async def chat(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> str:
        """发送多模态对话请求"""
        self._validate_messages(messages)
        
        api_messages = self._build_messages(messages, system_prompt)
        
        response = await self._client.chat.completions.create(
            model=self.model,
            messages=api_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        
        return response.choices[0].message.content or ""
    
    async def chat_stream(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> AsyncGenerator[str, None]:
        """流式对话请求"""
        self._validate_messages(messages)
        
        api_messages = self._build_messages(messages, system_prompt)
        
        stream = await self._client.chat.completions.create(
            model=self.model,
            messages=api_messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
