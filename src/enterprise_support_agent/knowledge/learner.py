"""
经验学习模块

从成功对话中自动提取和保存经验知识
"""

import json
import hashlib
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional

from ..context.session import UserSession
from ..llm.base import BaseLLM, Message, MessageRole


@dataclass
class LearnedExperience:
    """学习到的经验"""
    id: str  # 唯一标识
    question_summary: str  # 问题摘要
    solution_summary: str  # 解决方案摘要
    category: str  # 问题分类
    keywords: list[str]  # 关键词
    created_at: str  # 创建时间
    source_group_id: int  # 来源群号
    
    def to_markdown(self) -> str:
        """转换为 Markdown 格式"""
        return f"""## {self.question_summary}

**分类**: {self.category}
**关键词**: {', '.join(self.keywords)}
**来源**: 群 {self.source_group_id}
**时间**: {self.created_at}

### 问题描述
{self.question_summary}

### 解决方案
{self.solution_summary}
"""


# 用于提取经验的 prompt
EXPERIENCE_EXTRACTION_PROMPT = """请分析以下客服对话，判断是否值得保存为经验知识。

判断标准：
1. 问题是否具有一定的通用性（其他用户可能也会遇到）
2. 解决方案是否有价值（不是简单的引导看文档）
3. 是否是知识库中未明确记录的情况

如果值得保存，请提取以下信息并以 JSON 格式返回：
{
    "worth_saving": true,
    "question_summary": "问题的简洁描述",
    "solution_summary": "解决方案的详细描述",
    "category": "问题分类（如：接口对接、订单问题、权限问题等）",
    "keywords": ["关键词1", "关键词2"]
}

如果不值得保存（重复、太简单、或只是普通咨询），返回：
{
    "worth_saving": false,
    "reason": "不保存的原因"
}

对话内容：
"""


class ExperienceLearner:
    """
    经验学习器
    
    功能：
    - 从成功对话中提取可学习的经验
    - 去重检测（避免保存重复经验）
    - 持久化存储
    """
    
    # 表示问题成功解决的关键词
    SUCCESS_INDICATORS = [
        "好的", "明白了", "懂了", "谢谢", "感谢",
        "解决了", "可以了", "搞定了", "成功了",
        "OK", "ok", "Ok",
    ]
    
    def __init__(
        self,
        learned_dir: Path,
        llm: BaseLLM,
        index_file: Optional[Path] = None,
    ):
        self.learned_dir = learned_dir
        self.llm = llm
        self.index_file = index_file or (learned_dir / "index.json")
        
        # 经验索引（用于去重）
        self._index: dict[str, dict] = {}
        self._load_index()
    
    def _load_index(self) -> None:
        """加载经验索引"""
        if self.index_file.exists():
            try:
                self._index = json.loads(self.index_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._index = {}
    
    def _save_index(self) -> None:
        """保存经验索引"""
        self.learned_dir.mkdir(parents=True, exist_ok=True)
        self.index_file.write_text(
            json.dumps(self._index, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    
    def _generate_experience_id(self, content: str) -> str:
        """生成经验唯一标识"""
        return hashlib.md5(content.encode()).hexdigest()[:12]
    
    def _check_success_indicators(self, session: UserSession) -> bool:
        """检查对话是否包含成功解决的标识"""
        if len(session.messages) < 2:
            return False
        
        # 检查最后几条用户消息
        user_messages = [
            msg for msg in session.messages[-3:]
            if msg.role == MessageRole.USER
        ]
        
        for msg in user_messages:
            content = msg.content.strip()
            if any(indicator in content for indicator in self.SUCCESS_INDICATORS):
                return True
        
        return False
    
    def _is_duplicate(self, question_summary: str) -> bool:
        """检查是否为重复经验"""
        # 简单的相似度检测（后续可以升级为语义相似度）
        question_lower = question_summary.lower()
        
        for exp_id, exp_data in self._index.items():
            existing = exp_data.get("question_summary", "").lower()
            
            # 如果问题摘要高度相似，认为是重复
            common_words = set(question_lower.split()) & set(existing.split())
            if len(common_words) >= 3:
                return True
        
        return False
    
    async def analyze_conversation(
        self,
        session: UserSession,
        force: bool = False,
    ) -> Optional[LearnedExperience]:
        """
        分析对话，判断是否值得学习
        
        Args:
            session: 用户会话
            force: 是否强制分析（忽略成功标识检测）
            
        Returns:
            如果值得学习，返回经验对象；否则返回 None
        """
        # 检查是否有成功解决的标识
        if not force and not self._check_success_indicators(session):
            return None
        
        # 构建对话文本
        conversation_text = []
        for msg in session.messages:
            role = "用户" if msg.role == MessageRole.USER else "客服"
            conversation_text.append(f"{role}: {msg.content}")
        
        prompt = EXPERIENCE_EXTRACTION_PROMPT + "\n".join(conversation_text)
        
        # 调用 LLM 分析
        try:
            response = await self.llm.chat([
                Message(role=MessageRole.USER, content=prompt)
            ])
            
            # 解析响应
            # 尝试提取 JSON 部分
            json_match = response.strip()
            if "```json" in json_match:
                json_match = json_match.split("```json")[1].split("```")[0]
            elif "```" in json_match:
                json_match = json_match.split("```")[1].split("```")[0]
            
            result = json.loads(json_match)
            
            if not result.get("worth_saving"):
                return None
            
            # 检查是否重复
            if self._is_duplicate(result["question_summary"]):
                return None
            
            # 生成经验对象
            exp_id = self._generate_experience_id(
                result["question_summary"] + result["solution_summary"]
            )
            
            experience = LearnedExperience(
                id=exp_id,
                question_summary=result["question_summary"],
                solution_summary=result["solution_summary"],
                category=result.get("category", "未分类"),
                keywords=result.get("keywords", []),
                created_at=datetime.now().isoformat(),
                source_group_id=session.group_id,
            )
            
            return experience
            
        except (json.JSONDecodeError, KeyError) as e:
            # 解析失败，跳过
            return None
    
    async def save_experience(self, experience: LearnedExperience) -> bool:
        """
        保存经验到文件
        
        Args:
            experience: 经验对象
            
        Returns:
            是否保存成功
        """
        try:
            self.learned_dir.mkdir(parents=True, exist_ok=True)
            
            # 保存 Markdown 文件
            filename = f"{experience.id}_{experience.category}.md"
            file_path = self.learned_dir / filename
            file_path.write_text(experience.to_markdown(), encoding="utf-8")
            
            # 更新索引
            self._index[experience.id] = {
                "question_summary": experience.question_summary,
                "category": experience.category,
                "filename": filename,
                "created_at": experience.created_at,
            }
            self._save_index()
            
            return True
            
        except Exception as e:
            return False
    
    async def learn_from_session(
        self,
        session: UserSession,
        force: bool = False,
    ) -> Optional[LearnedExperience]:
        """
        从会话中学习经验（完整流程）
        
        Args:
            session: 用户会话
            force: 是否强制学习
            
        Returns:
            如果学习成功，返回经验对象
        """
        experience = await self.analyze_conversation(session, force)
        
        if experience:
            success = await self.save_experience(experience)
            if success:
                return experience
        
        return None
