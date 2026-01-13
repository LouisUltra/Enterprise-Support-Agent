"""
Google Gemini LLM 实现

支持 Gemini 系列多模态模型
"""

from typing import Optional, AsyncGenerator
import google.generativeai as genai
from google.generativeai.types import GenerationConfig

from .base import BaseLLM, Message, MessageRole, ImageData


class GeminiLLM(BaseLLM):
    """Google Gemini 多模态模型"""
    
    def __init__(self, model: str = "gemini-2.0-flash", api_key: str = ""):
        super().__init__(model, api_key)
        genai.configure(api_key=api_key)
        self._model = genai.GenerativeModel(model)
    
    def _build_content(self, message: Message) -> list:
        """
        构建 Gemini 格式的消息内容
        
        Gemini 的多模态格式：[text, {"mime_type": "image/jpeg", "data": bytes}, ...]
        """
        parts = []
        
        # 添加文本内容
        if message.content:
            parts.append(message.content)
        
        # 添加图片内容
        for image in message.images:
            parts.append({
                "mime_type": image.mime_type,
                "data": image.data,
            })
        
        return parts
    
    def _build_history(self, messages: list[Message]) -> list[dict]:
        """
        构建 Gemini 格式的对话历史
        
        注意：Gemini 的 role 只有 "user" 和 "model"
        """
        history = []
        
        for msg in messages[:-1]:  # 最后一条消息单独处理
            role = "model" if msg.role == MessageRole.ASSISTANT else "user"
            history.append({
                "role": role,
                "parts": self._build_content(msg),
            })
        
        return history
    
    async def chat(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> str:
        """发送多模态对话请求"""
        self._validate_messages(messages)
        
        # 配置生成参数
        generation_config = GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        )
        
        # 如果有系统提示词，需要重新创建模型实例
        model = self._model
        if system_prompt:
            model = genai.GenerativeModel(
                self.model,
                system_instruction=system_prompt,
            )
        
        # 构建对话
        if len(messages) == 1:
            # 单轮对话
            content = self._build_content(messages[0])
            response = await model.generate_content_async(
                content,
                generation_config=generation_config,
            )
        else:
            # 多轮对话
            history = self._build_history(messages)
            chat = model.start_chat(history=history)
            
            last_message = messages[-1]
            content = self._build_content(last_message)
            
            response = await chat.send_message_async(
                content,
                generation_config=generation_config,
            )
        
        return response.text
    
    async def chat_stream(
        self,
        messages: list[Message],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ) -> AsyncGenerator[str, None]:
        """流式对话请求"""
        self._validate_messages(messages)
        
        generation_config = GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        )
        
        model = self._model
        if system_prompt:
            model = genai.GenerativeModel(
                self.model,
                system_instruction=system_prompt,
            )
        
        if len(messages) == 1:
            content = self._build_content(messages[0])
            response = await model.generate_content_async(
                content,
                generation_config=generation_config,
                stream=True,
            )
        else:
            history = self._build_history(messages)
            chat = model.start_chat(history=history)
            last_message = messages[-1]
            content = self._build_content(last_message)
            
            response = await chat.send_message_async(
                content,
                generation_config=generation_config,
                stream=True,
            )
        
        async for chunk in response:
            if chunk.text:
                yield chunk.text
