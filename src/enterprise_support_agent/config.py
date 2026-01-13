"""
Configuration Management Module

Uses Pydantic Settings to manage all configuration, supporting loading from environment variables and .env files.
Supports multi-model configuration and dynamic switching.
"""

import os
from pathlib import Path
from functools import lru_cache
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root directory (config.py is in src/enterprise_support_agent/, go up 3 levels)
PROJECT_ROOT = Path(__file__).parent.parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


class ModelConfig:
    """Individual model configuration"""
    def __init__(self, name: str, api_key: str, api_base: str, model: str):
        self.name = name
        self.api_key = api_key
        self.api_base = api_base
        self.model = model
    
    def is_valid(self) -> bool:
        """Check if configuration is valid"""
        return bool(
            self.api_key 
            and self.api_base 
            and self.model 
            and not self.api_key.startswith("your_")
        )
    
    def __repr__(self):
        return f"ModelConfig(name={self.name}, model={self.model}, base={self.api_base})"


class Settings(BaseSettings):
    """
    Unified configuration class
    
    Uses flat structure to ensure .env file loads correctly
    """
    
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )
    
    # ==================== LLM Model Configuration ====================
    # Configure your LLM providers and models
    # At least one model must be configured for the agent to work
    active_model: str = Field(default="qwen", description="Currently active model name")
    
    # Gemini 配置
    gemini_api_key: str = Field(default="")
    gemini_api_base: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.0-flash")
    
    # Qwen 配置
    qwen_api_key: str = Field(default="")
    qwen_api_base: str = Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1")
    qwen_model: str = Field(default="qwen-vl-max")
    
    # Doubao 配置
    doubao_api_key: str = Field(default="")
    doubao_api_base: str = Field(default="https://ark.cn-beijing.volces.com/api/v3")
    doubao_model: str = Field(default="")
    
    # Kimi 配置
    kimi_api_key: str = Field(default="")
    kimi_api_base: str = Field(default="https://api.moonshot.cn/v1")
    kimi_model: str = Field(default="moonshot-v1-128k")
    
    # DeepSeek 配置
    deepseek_api_key: str = Field(default="")
    deepseek_api_base: str = Field(default="https://api.deepseek.com/v1")
    deepseek_model: str = Field(default="deepseek-chat")
    
    # ==================== Enterprise Database Configuration (Optional) ====================
    # Configure these if you want to enable database query features
    # The agent can request human assistance to query your enterprise database
    enterprise_db_host: str = Field(default="", description="Enterprise database host address")
    enterprise_db_port: int = Field(default=1521, description="Enterprise database port")
    enterprise_db_user: str = Field(default="", description="Enterprise database username (read-only recommended)")
    enterprise_db_password: str = Field(default="", description="Enterprise database password")
    enterprise_db_name: str = Field(default="", description="Enterprise database name/service name")
    auto_execute_sql: bool = Field(default=False, description="Whether to auto-execute SQL queries (use with caution)")
    db_max_rows: int = Field(default=100, description="Maximum rows to return from database queries")
    
    # ==================== IM Platform Configuration ====================
    # Configure your instant messaging platform (QQ, WeChat, Slack, etc.)
    driver: str = Field(default="~fastapi", description="NoneBot driver configuration")
    onebot_ws_urls: list[str] = Field(default=["ws://127.0.0.1:3001"], description="OneBot WebSocket URLs")
    qq_groups: list[int] = Field(default=[], description="QQ group IDs to monitor")
    admin_qq: int = Field(default=0, description="Administrator QQ number")
    staff_qq_list: list[int] = Field(default=[], description="Customer service staff QQ numbers")
    manual_query_qq_list: list[int] = Field(default=[], description="QQ numbers for human query assistance")
    manual_query_reminder_minutes: int = Field(default=30, description="Reminder interval for pending queries (minutes)")
    
    # ==================== Behavior Configuration ====================
    # Configure agent behavior and performance settings
    message_buffer_seconds: int = Field(default=45, ge=10, le=120, description="Seconds to wait before processing messages (aggregation)")
    session_timeout_minutes: int = Field(default=30, ge=5, le=120, description="Session timeout in minutes")
    session_max_size_gb: float = Field(default=5.0, ge=0.1, le=100.0, description="Maximum session storage size (GB)")
    
    # ==================== Model Management Methods ====================
    
    def get_model_config(self, name: str) -> Optional[ModelConfig]:
        """Get configuration for specified model"""
        name_lower = name.lower()
        
        configs = {
            "gemini": ModelConfig(
                "gemini",
                self.gemini_api_key,
                self.gemini_api_base,
                self.gemini_model,
            ),
            "qwen": ModelConfig(
                "qwen",
                self.qwen_api_key,
                self.qwen_api_base,
                self.qwen_model,
            ),
            "doubao": ModelConfig(
                "doubao",
                self.doubao_api_key,
                self.doubao_api_base,
                self.doubao_model,
            ),
            "kimi": ModelConfig(
                "kimi",
                self.kimi_api_key,
                self.kimi_api_base,
                self.kimi_model,
            ),
            "deepseek": ModelConfig(
                "deepseek",
                self.deepseek_api_key,
                self.deepseek_api_base,
                self.deepseek_model,
            ),
        }
        
        return configs.get(name_lower)
    
    def get_active_config(self) -> Optional[ModelConfig]:
        """Get currently active model configuration"""
        return self.get_model_config(self.active_model)
    
    def get_available_models(self) -> list[str]:
        """Get list of all configured valid models"""
        all_models = ["gemini", "qwen", "doubao", "kimi", "deepseek"]
        return [name for name in all_models if self.get_model_config(name).is_valid()]
    
    # ==================== Path Properties ====================
    
    @property
    def project_root(self) -> Path:
        """Project root directory"""
        return PROJECT_ROOT
    
    @property
    def knowledge_base_dir(self) -> Path:
        """Knowledge base directory"""
        return PROJECT_ROOT / "knowledge_base_examples"
    
    @property
    def prompt_file(self) -> Path:
        """System prompt file path"""
        prompt_path = PROJECT_ROOT / "prompts" / "system_prompt.md"
        # Fallback to legacy Chinese prompt if new one doesn't exist
        if not prompt_path.exists():
            legacy_path = PROJECT_ROOT / "提示词.md"
            if legacy_path.exists():
                return legacy_path
        return prompt_path
    
    @property
    def learned_knowledge_dir(self) -> Path:
        """Learned knowledge directory"""
        return PROJECT_ROOT / "data" / "learned_knowledge"
    
    @property
    def sessions_db(self) -> Path:
        """Session storage database path"""
        return PROJECT_ROOT / "data" / "sessions.db"
    
    @property
    def redlines_file(self) -> Path:
        """Core rules file path (manually maintained)"""
        return PROJECT_ROOT / "data" / "redlines.md"
    
    @property
    def corrections_file(self) -> Path:
        """Corrections log file path (append-only)"""
        return PROJECT_ROOT / "data" / "corrections.md"
    
    @property
    def redline_additions_file(self) -> Path:
        """Additional rules file path (append-only)"""
        return PROJECT_ROOT / "data" / "redline_additions.md"
    
    @property
    def human_experience_file(self) -> Path:
        """Human experience file path (append-only)"""
        return PROJECT_ROOT / "data" / "human_experience.md"
    
    # ==================== Compatibility Properties (maintain backward compatibility) ====================
    
    @property
    def llm(self):
        """LLM configuration (backward compatibility)"""
        return self
    
    @property
    def database(self):
        """Database configuration (backward compatibility)"""
        class DBConfig:
            pass
        db = DBConfig()
        db.host = self.enterprise_db_host
        db.port = self.enterprise_db_port
        db.user = self.enterprise_db_user
        db.password = self.enterprise_db_password
        db.name = self.enterprise_db_name
        db.auto_execute_sql = self.auto_execute_sql
        db.max_rows = self.db_max_rows
        return db
    
    @property
    def qq_bot(self):
        """IM platform configuration (backward compatibility)"""
        class QQConfig:
            pass
        qq = QQConfig()
        qq.onebot_ws_urls = self.onebot_ws_urls
        qq.qq_groups = self.qq_groups
        qq.admin_qq = self.admin_qq
        return qq
    
    @property
    def behavior(self):
        """Behavior configuration (backward compatibility)"""
        class BehaviorConfig:
            pass
        b = BehaviorConfig()
        b.message_buffer_seconds = self.message_buffer_seconds
        b.session_timeout_minutes = self.session_timeout_minutes
        return b


@lru_cache
def get_settings() -> Settings:
    """Get configuration singleton"""
    return Settings()


def reload_settings() -> Settings:
    """Reload configuration (clear cache)"""
    get_settings.cache_clear()
    return get_settings()
