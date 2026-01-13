"""
LLM 层模块

提供多模态大语言模型的统一抽象接口
"""

from .base import BaseLLM, Message, ImageData
from .gemini import GeminiLLM
from .openai_compat import OpenAICompatLLM
from .prompt_engine import PromptEngine

__all__ = [
    "BaseLLM",
    "Message",
    "ImageData",
    "GeminiLLM",
    "OpenAICompatLLM",
    "PromptEngine",
]
