"""
人工反馈处理器

处理人工通过私信发送的反馈，更新红线规则和经验知识库
"""

import re
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from nonebot.log import logger


class FeedbackType(str, Enum):
    """反馈类型"""
    REDLINE = "redline"          # 红线规则
    CORRECTION = "correction"    # 纠正错误回答
    EXPERIENCE = "experience"    # 新增经验


@dataclass
class ParsedFeedback:
    """解析后的反馈"""
    type: FeedbackType
    title: str
    content: str
    detail: str = ""
    source_qq: int = 0
    timestamp: datetime = None


class FeedbackHandler:
    """
    人工反馈处理器
    
    支持的反馈格式：
    - #红线 [问题描述] + 说明：[详细说明]
    - #纠正 [错误回答] + 正确：[正确回答]
    - #经验 [场景描述] + 要点：[关键知识点]
    """
    
    # 反馈模式匹配
    PATTERNS = {
        FeedbackType.REDLINE: re.compile(
            r'#红线\s*(.+?)(?:\n|$)(?:说明[：:]\s*(.+))?',
            re.DOTALL
        ),
        FeedbackType.CORRECTION: re.compile(
            r'#纠正\s*(.+?)(?:\n|$)(?:正确[：:]\s*(.+))?',
            re.DOTALL
        ),
        FeedbackType.EXPERIENCE: re.compile(
            r'#经验\s*(.+?)(?:\n|$)(?:要点[：:]\s*(.+))?',
            re.DOTALL
        ),
    }
    
    def __init__(
        self,
        redlines_file: Path,
        human_experience_file: Path,
        corrections_file: Path = None,
        redline_additions_file: Path = None,
    ):
        self.redlines_file = redlines_file
        self.human_experience_file = human_experience_file
        # 新增：独立的纠错和红线补充文件
        self.corrections_file = corrections_file or redlines_file.parent / "corrections.md"
        self.redline_additions_file = redline_additions_file or redlines_file.parent / "redline_additions.md"
        
        # 确保文件存在
        self._ensure_files_exist()
    
    def _ensure_files_exist(self) -> None:
        """确保反馈文件存在"""
        if not self.redlines_file.exists():
            self.redlines_file.parent.mkdir(parents=True, exist_ok=True)
            self.redlines_file.write_text(
                "# 红线规则\n\n> ⚠️ 智能体必须遵守的边界与纠正\n\n",
                encoding="utf-8"
            )
        
        if not self.human_experience_file.exists():
            self.human_experience_file.parent.mkdir(parents=True, exist_ok=True)
            self.human_experience_file.write_text(
                "# 人工添加经验\n\n> 📝 由人工通过反馈添加的经验知识\n\n",
                encoding="utf-8"
            )
        
        # 确保纠错文件存在
        if not self.corrections_file.exists():
            self.corrections_file.parent.mkdir(parents=True, exist_ok=True)
            self.corrections_file.write_text(
                "# 纠错记录\n\n> 📝 由人工通过反馈添加的纠错内容\n\n",
                encoding="utf-8"
            )
        
        # 确保红线补充文件存在
        if not self.redline_additions_file.exists():
            self.redline_additions_file.parent.mkdir(parents=True, exist_ok=True)
            self.redline_additions_file.write_text(
                "# 红线补充\n\n> ⚠️ 由人工通过反馈添加的红线规则\n\n",
                encoding="utf-8"
            )
    
    def is_feedback_message(self, message: str) -> bool:
        """检查消息是否是反馈格式"""
        return any(
            message.strip().startswith(prefix) 
            for prefix in ["#红线", "#纠正", "#经验"]
        )
    
    def parse_feedback(self, message: str, source_qq: int = 0) -> Optional[ParsedFeedback]:
        """
        解析反馈消息
        
        Returns:
            ParsedFeedback 对象，如果无法解析返回 None
        """
        message = message.strip()
        
        for feedback_type, pattern in self.PATTERNS.items():
            match = pattern.match(message)
            if match:
                title = match.group(1).strip() if match.group(1) else ""
                detail = match.group(2).strip() if match.lastindex >= 2 and match.group(2) else ""
                
                return ParsedFeedback(
                    type=feedback_type,
                    title=title,
                    content=message,
                    detail=detail,
                    source_qq=source_qq,
                    timestamp=datetime.now(),
                )
        
        return None
    
    def save_feedback(self, feedback: ParsedFeedback) -> bool:
        """
        保存反馈到对应文件
        
        Returns:
            是否保存成功
        """
        try:
            if feedback.type == FeedbackType.REDLINE:
                return self._save_redline(feedback)
            elif feedback.type == FeedbackType.CORRECTION:
                return self._save_correction(feedback)
            elif feedback.type == FeedbackType.EXPERIENCE:
                return self._save_experience(feedback)
            return False
        except Exception as e:
            logger.exception(f"[人工反馈] 保存失败: {e}")
            return False
    
    def _save_redline(self, feedback: ParsedFeedback) -> bool:
        """保存红线规则"""
        content = self.redlines_file.read_text(encoding="utf-8")
        
        timestamp = feedback.timestamp.strftime("%Y-%m-%d %H:%M")
        new_entry = (
            f"\n## {feedback.title}\n"
            f"- 添加时间：{timestamp}\n"
            f"- 添加人：QQ {feedback.source_qq}\n"
        )
        
        if feedback.detail:
            new_entry += f"- 说明：{feedback.detail}\n"
        
        content += new_entry
        self.redlines_file.write_text(content, encoding="utf-8")
        
        logger.info(f"[人工反馈] 已添加红线规则: {feedback.title}")
        return True
    
    def _save_correction(self, feedback: ParsedFeedback) -> bool:
        """保存纠正（也放到红线文件）"""
        content = self.redlines_file.read_text(encoding="utf-8")
        
        timestamp = feedback.timestamp.strftime("%Y-%m-%d %H:%M")
        new_entry = (
            f"\n## 纠正：{feedback.title}\n"
            f"- 添加时间：{timestamp}\n"
            f"- 添加人：QQ {feedback.source_qq}\n"
        )
        
        if feedback.detail:
            new_entry += f"- 正确回答：{feedback.detail}\n"
        
        content += new_entry
        self.redlines_file.write_text(content, encoding="utf-8")
        
        logger.info(f"[人工反馈] 已添加纠正规则: {feedback.title}")
        return True
    
    def _save_experience(self, feedback: ParsedFeedback) -> bool:
        """保存经验知识"""
        content = self.human_experience_file.read_text(encoding="utf-8")
        
        timestamp = feedback.timestamp.strftime("%Y-%m-%d %H:%M")
        new_entry = (
            f"\n## {feedback.title}\n"
            f"- 添加时间：{timestamp}\n"
            f"- 添加人：QQ {feedback.source_qq}\n"
        )
        
        if feedback.detail:
            new_entry += f"- 要点：{feedback.detail}\n"
        
        content += new_entry
        self.human_experience_file.write_text(content, encoding="utf-8")
        
        logger.info(f"[人工反馈] 已添加经验: {feedback.title}")
        return True
    
    def save_formatted_feedback(self, feedback: ParsedFeedback, formatted_content: str) -> bool:
        """
        保存经过 LLM 整理的反馈内容
        
        Args:
            feedback: 原始反馈信息（包含类型、来源等元信息）
            formatted_content: LLM 整理后的结构化内容
        """
        try:
            timestamp = feedback.timestamp.strftime("%Y-%m-%d %H:%M")
            
            # 根据类型选择保存位置（使用独立文件，追加方式）
            if feedback.type == FeedbackType.CORRECTION:
                target_file = self.corrections_file
                section_prefix = "## 纠错"
            elif feedback.type == FeedbackType.REDLINE:
                target_file = self.redline_additions_file
                section_prefix = "## 红线"
            else:
                target_file = self.human_experience_file
                section_prefix = "## 经验"
            
            content = target_file.read_text(encoding="utf-8")
            
            new_entry = (
                f"\n{section_prefix}\n"
                f"- 添加时间：{timestamp}\n"
                f"- 添加人：QQ {feedback.source_qq}\n"
                f"\n{formatted_content}\n"
            )
            
            content += new_entry
            target_file.write_text(content, encoding="utf-8")
            
            logger.info(f"[人工反馈] 已保存到 {target_file.name}")
            return True
            
        except Exception as e:
            logger.exception(f"[人工反馈] 保存格式化反馈失败: {e}")
            return False
    
    def get_help_message(self) -> str:
        """获取反馈格式帮助信息"""
        return (
            "📝 反馈格式说明\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "【红线规则】智能体绝对不能做的事\n"
            "#红线 [问题描述]\n"
            "说明：[详细说明]\n"
            "\n"
            "【纠正错误】修正智能体的错误回答\n"
            "#纠正 [错误回答]\n"
            "正确：[正确回答]\n"
            "\n"
            "【添加经验】新增有用的经验知识\n"
            "#经验 [场景描述]\n"
            "要点：[关键知识点]\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "示例：\n"
            "#红线 不要告诉客户初始密码\n"
            "说明：出于安全考虑，初始密码不能通过群聊告知"
        )
