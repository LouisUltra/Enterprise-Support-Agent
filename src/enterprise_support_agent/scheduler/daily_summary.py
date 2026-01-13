"""
每日总结调度器

使用 APScheduler 定时执行对话总结任务
"""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from nonebot.log import logger

from ..config import get_settings, Settings
from ..llm.openai_compat import OpenAICompatLLM
from ..context.session import SessionManager


# 总结用的 Prompt
SUMMARY_PROMPT = """请根据以下今日的客服对话记录，总结出有价值的经验知识。

总结要求：
1. 提取常见问题及其标准回答
2. 记录特殊案例和处理方式
3. 识别可能需要更新知识库的信息
4. 标记需要人工跟进的问题

请按以下格式输出：

## 今日统计
- 总对话数：X
- 典型问题数：Y

## 典型问答摘要
### 1. [问题类型]
- 问题：...
- 回答要点：...
- 备注：...

## 需要跟进的问题
（如有）

## 知识库更新建议
（如有）

今日对话记录：
"""


class DailySummaryScheduler:
    """每日总结调度器"""
    
    def __init__(
        self,
        settings: Settings,
        session_manager: SessionManager,
        summary_dir: Path,
    ):
        self.settings = settings
        self.session_manager = session_manager
        self.summary_dir = summary_dir
        self.scheduler: Optional[AsyncIOScheduler] = None
        self._llm: Optional[OpenAICompatLLM] = None
        
        # 确保目录存在
        self.summary_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_summary_llm(self) -> OpenAICompatLLM:
        """获取用于总结的 LLM（使用 Doubao）"""
        if self._llm is None:
            config = self.settings.get_model_config("doubao")
            if not config or not config.is_valid():
                raise RuntimeError("Doubao 模型未配置，无法执行每日总结")
            
            self._llm = OpenAICompatLLM(
                api_key=config.api_key,
                api_base=config.api_base,
                model=config.model,
            )
        return self._llm
    
    def _collect_today_conversations(self) -> list[str]:
        """收集今日所有对话"""
        conversations = []
        
        for session in self.session_manager._sessions.values():
            if not session.messages:
                continue
            
            # 检查是否是今天的对话
            if session.last_active.date() != datetime.now().date():
                continue
            
            # 格式化对话
            conv_lines = [f"【用户: {session.user_id}】"]
            for msg in session.messages:
                role = "用户" if msg.role.value == "user" else "助手"
                content = msg.content[:500]  # 限制长度
                conv_lines.append(f"{role}: {content}")
            
            conversations.append("\n".join(conv_lines))
        
        return conversations
    
    async def run_summary(self) -> Optional[str]:
        """
        执行每日总结
        
        Returns:
            总结内容，如果失败返回 None
        """
        logger.info("[每日总结] 开始执行...")
        
        try:
            # 收集今日对话
            conversations = self._collect_today_conversations()
            
            if not conversations:
                logger.info("[每日总结] 今日无对话记录")
                return None
            
            logger.info(f"[每日总结] 收集到 {len(conversations)} 个对话")
            
            # 构建 Prompt
            all_convs = "\n\n---\n\n".join(conversations)
            full_prompt = SUMMARY_PROMPT + all_convs
            
            # 调用 LLM 总结
            llm = self._get_summary_llm()
            summary = await llm.generate(full_prompt)
            
            # 保存总结
            today = datetime.now().strftime("%Y-%m-%d")
            summary_file = self.summary_dir / f"summary_{today}.md"
            
            full_content = f"# {today} 每日总结\n\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n{summary}"
            summary_file.write_text(full_content, encoding="utf-8")
            
            logger.info(f"[每日总结] 已保存到 {summary_file}")
            
            return summary
            
        except Exception as e:
            logger.exception(f"[每日总结] 执行失败: {e}")
            return None
    
    def start(self, hour: int = 23, minute: int = 30) -> None:
        """
        启动定时调度器
        
        Args:
            hour: 执行小时（默认 23 点）
            minute: 执行分钟（默认 30 分）
        """
        if self.scheduler is not None:
            logger.warning("[每日总结] 调度器已启动")
            return
        
        self.scheduler = AsyncIOScheduler()
        
        # 添加每日任务
        self.scheduler.add_job(
            self.run_summary,
            CronTrigger(hour=hour, minute=minute),
            id="daily_summary",
            name="每日对话总结",
            replace_existing=True,
        )
        
        self.scheduler.start()
        logger.info(f"[每日总结] 调度器已启动，每天 {hour:02d}:{minute:02d} 执行")
    
    def stop(self) -> None:
        """停止调度器"""
        if self.scheduler:
            self.scheduler.shutdown()
            self.scheduler = None
            logger.info("[每日总结] 调度器已停止")
    
    async def run_now(self) -> Optional[str]:
        """立即执行一次总结（用于测试）"""
        return await self.run_summary()
