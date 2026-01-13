"""
Agent Core Processor

Integrates all modules, processes user messages and generates responses
Supports multi-model configuration and dynamic switching
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional
from pathlib import Path

from ..config import Settings, ModelConfig
from ..llm.base import BaseLLM, Message, MessageRole, ImageData
from ..llm.openai_compat import OpenAICompatLLM
from ..llm.prompt_engine import PromptEngine
from ..context.session import SessionManager, UserSession
from ..security.filters import SecurityFilter, RiskLevel
from ..database.enterprise_query import EnterpriseDatabase
from ..knowledge.loader import KnowledgeLoader
from ..knowledge.learner import ExperienceLearner


class ResponseMode(str, Enum):
    """Response modes"""
    DIRECT_REPLY = "direct_reply"  # Mode A: Direct reply to customer
    INTERNAL_COMMAND = "internal_command"  # Mode B: Internal command (human assistance needed)
    BOUNDARY = "boundary"  # Mode C: Boundary definition (out of scope)


@dataclass
class AgentResponse:
    """Agent response"""
    mode: ResponseMode
    content: str  # Response content
    model_used: str = ""  # Model name used
    internal_command: Optional[str] = None  # Internal command (Mode B only)
    sql_query: Optional[str] = None  # SQL query statement (Mode B only)
    warning: Optional[str] = None  # Security warning


class CustomerServiceAgent:
    """
    Enterprise Support Agent
    
    Responsibilities:
    1. Receive user messages (text + images)
    2. Security checks
    3. Call LLM to generate responses
    4. Identify response mode and dispatch
    5. Learn from successful interactions
    
    Multi-model support:
    - Dynamically switch between different LLMs (Gemini/Qwen/Doubao/Kimi/DeepSeek)
    - Support multi-model comparison testing
    """
    
    def __init__(self, settings: Settings):
        self.settings = settings
        
        # LLM instance cache (multi-model support)
        self._llm_cache: dict[str, BaseLLM] = {}
        
        # Initialize prompt engine
        self.prompt_engine = PromptEngine(
            prompt_file=settings.prompt_file,
            knowledge_base_dir=settings.knowledge_base_dir,
            learned_knowledge_dir=settings.learned_knowledge_dir,
            redlines_file=settings.redlines_file,
            corrections_file=settings.corrections_file,
            redline_additions_file=settings.redline_additions_file,
            human_experience_file=settings.human_experience_file,
        )
        
        # Initialize session persistent storage
        from ..context.session_storage import SessionStorage
        self.session_storage = SessionStorage(
            db_path=settings.sessions_db,
            max_size_gb=settings.session_max_size_gb,
        )
        
        # Initialize session manager (with persistence)
        self.session_manager = SessionManager(
            timeout_minutes=settings.behavior.session_timeout_minutes,
            storage=self.session_storage,
        )
        
        # Initialize security filter
        self.security_filter = SecurityFilter()
        
        # Initialize knowledge base loader
        self.knowledge_loader = KnowledgeLoader(
            knowledge_dir=settings.knowledge_base_dir,
            learned_dir=settings.learned_knowledge_dir,
        )
        
        # Initialize database (lazy connection)
        self.database: Optional[EnterpriseDatabase] = None
        if settings.database.host and settings.database.host != "your_database_host":
            self.database = EnterpriseDatabase(
                host=settings.database.host,
                port=settings.database.port,
                user=settings.database.user,
                password=settings.database.password,
                database=settings.database.name,
                max_rows=settings.database.max_rows,
            )
    
    def _get_llm(self, model_name: Optional[str] = None) -> BaseLLM:
        """
        Get LLM instance (with caching)
        
        Args:
            model_name: Model name, None uses currently active model
            
        Returns:
            LLM instance
        """
        if model_name is None:
            model_name = self.settings.llm.active_model
        
        model_name = model_name.lower()
        
        # Check cache
        if model_name in self._llm_cache:
            return self._llm_cache[model_name]
        
        # Get model configuration
        config = self.settings.llm.get_model_config(model_name)
        if not config or not config.is_valid():
            raise ValueError(f"Model.*not configured or invalid")
        
        # 创建 LLM instance（所有模型都使用 OpenAI 兼容接口）
        llm = OpenAICompatLLM(
            model=config.model,
            api_key=config.api_key,
            base_url=config.api_base,
        )
        
        # Cache
        self._llm_cache[model_name] = llm
        return llm
    
    @property
    def llm(self) -> BaseLLM:
        """Get currently active LLM"""
        return self._get_llm()
    
    @property
    def active_model(self) -> str:
        """Get currently active model name"""
        return self.settings.llm.active_model
    
    def get_available_models(self) -> list[str]:
        """Get list of all available models"""
        return self.settings.llm.get_available_models()
    
    def switch_model(self, model_name: str) -> bool:
        """
        Switch currently used model
        
        Args:
            model_name: Target model name
            
        Returns:
            Whether switch was successful
        """
        config = self.settings.llm.get_model_config(model_name)
        if not config or not config.is_valid():
            return False
        
        self.settings.llm.active_model = model_name
        return True
    
    async def compare_models(
        self,
        content: str,
        images: list[ImageData] | None = None,
        models: list[str] | None = None,
    ) -> dict[str, str]:
        """
        Generate answers using multiple models for the same question, for comparison
        
        Args:
            content: Message content
            images: Image list
            models: List of models to compare, None uses all available models
            
        Returns:
            {model_name: response_content} dictionary
        """
        if models is None:
            models = self.get_available_models()
        
        results = {}
        system_prompt = self.prompt_engine.build_system_prompt()
        
        message = Message(
            role=MessageRole.USER,
            content=content,
            images=images or [],
        )
        
        for model_name in models:
            try:
                llm = self._get_llm(model_name)
                response = await llm.chat(
                    messages=[message],
                    system_prompt=system_prompt,
                    temperature=0.7,
                )
                results[model_name] = response
            except Exception as e:
                results[model_name] = f"[Error] {str(e)}"
        
        return results
    
    def _parse_response_mode(self, response: str) -> tuple[ResponseMode, str, Optional[str]]:
        """
        Parse LLM response, identify response mode
        
        Returns:
            (mode, response_content, internal_command/SQL)
        """
        response = response.strip()
        
        # Check if internal command mode
        if "[INTERNAL_COMMAND]" in response:
            mode = ResponseMode.INTERNAL_COMMAND
            
            # Extract SQL statement
            sql_match = re.search(r'(?:SQL[：:]\s*|sql[：:]\s*)([^\n]+)', response)
            sql_query = sql_match.group(1).strip() if sql_match else None
            
            return mode, response, sql_query
        
        # Check if boundary mode
        boundary_indicators = [
            "business policy scope",
            "technical support cannot",
            "suggest consulting relevant business department",
        ]
        if any(indicator in response for indicator in boundary_indicators):
            return ResponseMode.BOUNDARY, response, None
        
        # Default to direct reply mode
        return ResponseMode.DIRECT_REPLY, response, None
    
    async def process_message(
        self,
        group_id: int,
        user_id: str,
        content: str,
        images: list[ImageData] | None = None,
        model_name: Optional[str] = None,
    ) -> AgentResponse:
        """
        Process user message
        
        Args:
            group_id: Group ID
            user_id: User ID
            content: 消息文本
            images: Image list
            model_name: 指定使用的模型，None 使用当前激活模型
            
        Returns:
            智能体响应
        """
        images = images or []
        used_model = model_name or self.active_model
        
        # 1. 安全检查
        security_result = self.security_filter.check_message(content)
        
        if not security_result.is_safe:
            return AgentResponse(
                mode=ResponseMode.DIRECT_REPLY,
                content=security_result.suggested_response or "抱歉，无法处理您的请求。",
                model_used=used_model,
                warning=security_result.reason,
            )
        
        # 2. 获取用户会话
        session = self.session_manager.get_session(group_id, user_id)
        
        # 3. 添加用户消息到上下文（同时持久化）
        self.session_manager.add_user_message(
            group_id=group_id,
            user_id=user_id,
            content=content,
            user_nickname=user_id,  # 这里使用 user_id 作为昵称
            images=images,
        )
        
        # 4. 构建系统提示词
        system_prompt = self.prompt_engine.build_system_prompt()
        
        # 5. 获取上下文消息
        context_messages = session.get_context_messages()
        
        # 6. 调用 LLM
        try:
            llm = self._get_llm(model_name)
            response_text = await llm.chat(
                messages=context_messages,
                system_prompt=system_prompt,
                temperature=0.7,
            )
        except Exception as e:
            return AgentResponse(
                mode=ResponseMode.DIRECT_REPLY,
                content=f"抱歉，系统暂时出现问题，请稍后重试。",
                model_used=used_model,
                warning=str(e),
            )
        
        # 7. 解析响应模式
        mode, reply_content, sql_query = self._parse_response_mode(response_text)
        
        # 8. 保存助手回复到上下文（同时持久化）
        self.session_manager.add_assistant_message(
            group_id=group_id,
            user_id=user_id,
            content=response_text,
        )
        
        # 9. 构建响应
        response = AgentResponse(
            mode=mode,
            content=reply_content,
            model_used=used_model,
            sql_query=sql_query,
        )
        
        # 如果有安全警告，附加
        if security_result.risk_level == RiskLevel.WARNING:
            response.warning = security_result.reason
        
        return response
    
    async def update_context_only(
        self,
        group_id: int,
        user_id: str,
        content: str,
        images: list[ImageData] | None = None,
    ) -> None:
        """
        仅更新用户上下文，不触发 LLM 回复
        
        用于客服已回复的情况，将消息保存到上下文以便后续追问
        
        Args:
            group_id: Group ID
            user_id: 用户标识
            content: Message content
            images: Image list
        """
        images = images or []
        
        # 获取用户会话
        session = self.session_manager.get_session(group_id, user_id)
        
        # 添加消息到上下文（标记为客服回复）
        session.add_user_message(content, images)
    
    async def execute_sql_query(self, sql: str) -> str:
        """
        执行 SQL 查询并返回格式化结果
        
        Args:
            sql: SQL 查询语句
            
        Returns:
            格式化的查询结果
        """
        if not self.database:
            return "数据库未配置，无法执行查询"
        
        result = await self.database.execute_query(sql)
        return self.database.format_result_for_display(result)
    
    async def generate_hold_message(self, customer_question: str) -> str:
        """
        生成"稳住"客户的消息
        
        当需要人工查询时，先用这个消息安抚客户
        
        Args:
            customer_question: 客户的问题
            
        Returns:
            安抚消息
        """
        prompt = f"""客户提出了以下问题，但我需要查询后台数据才能回答。
请生成一条简短友好的消息，告诉客户我正在帮他查询，请稍等。

客户问题：{customer_question[:200]}

要求：
1. 语气友好亲切
2. 说明正在查询后台/技术部门
3. 请客户稍等
4. 不要超过50字
5. 每次措辞要略有变化，不要机械重复

请直接输出Message content，不要加任何前缀。"""
        
        try:
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            messages = [Message(role=MessageRole.USER, content=prompt)]
            return await llm.chat(messages)
        except Exception as e:
            return "收到您的问题，我正在帮您查询后台数据，请稍等片刻~"
    
    async def evaluate_human_response(
        self,
        original_question: str,
        query_request: str,
        human_response: str,
        human_images: list[ImageData] | None = None,
    ) -> tuple[bool, str]:
        """
        评估人工回复是否满足查询需求
        
        Args:
            original_question: 客户原始问题
            query_request: 发给人工的查询请求
            human_response: 人工回复内容
            human_images: 人工提供的Image list
            
        Returns:
            (是否满足, 最终回复/追问内容)
        """
        # 构建包含图片信息的提示
        image_hint = ""
        if human_images:
            image_hint = f"\n\n【重要】人工提供了 {len(human_images)} 张截图，请仔细查看图片内容！图片中的信息比文字描述更准确可靠。"
        
        prompt = f"""评估以下人工查询回复，判断是否可以回复客户。

客户原始问题：
{original_question[:300]}

查询需求：
{query_request[:300]}

人工提供的信息（可能包含多次回复）：
{human_response}{image_hint}

【核心原则】：遵循人工指令！
- 人工的回复代表了人工的判断和指示
- 只要人工给出了明确的回复方向，就应该执行
- 即使人工说"查不到/暂时无法处理/请稍后再问"，这也是有效回复

判断标准（宽松执行）：
1. 人工提供了直接答案？→ 满足，据此回复客户
2. 人工提供了图片信息？→ 满足，基于图片内容回复
3. 人工说"查不到/下午再问/让客户等待"？→ 满足，按人工指示回复客户
4. 人工给出了任何可传达给客户的信息？→ 满足
5. 人工的回复完全无法理解或与问题无关？→ 不满足

只有在人工回复完全无法理解、或明显答非所问时，才判断为"不满足"。

请按以下格式回复：
满足：是/否
内容：[如果满足则是给客户的完整回答；如果不满足则简要说明问题]"""
        
        try:
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            # 构建多模态消息：包含文本和图片
            messages = [Message(role=MessageRole.USER, content=prompt, images=human_images or [])]
            response = await llm.chat(messages)
            
            # 解析响应
            is_sufficient = "满足：是" in response or "满足:是" in response
            
            # 提取内容
            content_match = re.search(r'内容[：:]\s*(.+)', response, re.DOTALL)
            if content_match:
                content = content_match.group(1).strip()
            else:
                content = response
            
            return is_sufficient, content
            
        except Exception as e:
            # 出错时保守处理，让人工继续补充
            return False, f"抱歉，处理回复时出现问题，请再补充一下信息。错误：{str(e)[:50]}"
    
    async def learn_from_feedback(
        self,
        group_id: int,
        user_id: str,
        force: bool = False,
    ) -> bool:
        """
        从用户反馈中学习经验
        
        Args:
            group_id: Group ID
            user_id: User ID
            force: 是否强制学习
            
        Returns:
            是否成功学习
        """
        session = self.session_manager.get_session(group_id, user_id)
        
        # 使用当前激活的 LLM 进行经验提取
        learner = ExperienceLearner(
            learned_dir=self.settings.learned_knowledge_dir,
            llm=self.llm,
        )
        
        experience = await learner.learn_from_session(session, force)
        
        if experience:
            # 重新加载知识库
            self.knowledge_loader.reload()
            self.prompt_engine.reload()
            return True
        
        return False
    
    async def initialize(self) -> None:
        """初始化智能体"""
        # 预加载知识库
        self.knowledge_loader.load()
        self.knowledge_loader.load_learned_knowledge()
        
        # 启动会话清理任务
        await self.session_manager.start_cleanup_loop()
        
        # 初始化数据库连接
        if self.database:
            try:
                await self.database.initialize()
            except Exception as e:
                print(f"数据库初始化失败: {e}")
        
        # 打印可用模型
        available = self.get_available_models()
        print(f"可用模型: {available}")
        print(f"当前激活: {self.active_model}")
    
    async def shutdown(self) -> None:
        """关闭智能体"""
        self.session_manager.stop_cleanup_loop()
        
        if self.database:
            await self.database.close()
    
    async def revise_customer_response(
        self,
        original_question: str,
        previous_response: str,
        review_feedback: str,
    ) -> str:
        """
        根据人工审核意见修订给客户的回复
        
        Args:
            original_question: 客户原始问题
            previous_response: 之前准备的回复
            review_feedback: 人工审核意见
            
        Returns:
            修订后的回复内容
        """
        prompt = f"""请根据审核意见修改给客户的回复。

【客户原问题】
{original_question}

【原回复】
{previous_response}

【审核意见】
{review_feedback}

【要求】
1. 根据审核意见修改回复内容
2. 保持纯文本格式，可直接发送给客户
3. 保持专业、简洁的语气
4. 称呼客户为"老师"

请输出修改后的完整回复："""
        
        try:
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            messages = [Message(role=MessageRole.USER, content=prompt)]
            response = await llm.chat(messages)
            return response.strip()
        except Exception as e:
            logger.exception(f"修订回复失败: {e}")
            # 如果修订失败，返回原回复
            return previous_response

