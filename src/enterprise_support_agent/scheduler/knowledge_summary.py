"""
层级知识总结调度器

按照 小时 -> 日 -> 周 -> 月 的层级进行对话经验总结
"""

import asyncio
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from nonebot.log import logger

from ..config import get_settings, Settings
from ..llm.openai_compat import OpenAICompatLLM
from ..context.session import SessionManager


# 总结用的 Prompt 模板
MORNING_SUMMARY_PROMPT = """请根据以下今日上午（9:00-12:00）的客服对话，提取有价值的经验：

{conversations}

请总结：
1. 常见问题及标准回答
2. 特殊案例和处理方式
3. 需要注意的知识点

格式：简洁的要点列表"""

DAILY_SUMMARY_PROMPT = """请根据以下今日全天的客服对话，生成今日总结：

{conversations}

请输出：
## 今日统计
- 对话数：{count}

## 典型问题与解答
（按类型归纳）

## 需要记录的经验
（值得长期保留的知识点）

## 需要关注的问题
（如有待跟进的情况）"""

WEEKLY_SUMMARY_PROMPT = """请根据以下本周各日的对话总结，生成周报：

{daily_summaries}

请输出：
# 本周总结 {week_range}

## 本周概况
- 工作日数：{day_count}
- 主要问题类型分布

## 本周重要经验
（可作为知识库补充的内容）

## 改进建议
（基于本周情况的优化建议）"""

MONTHLY_SUMMARY_PROMPT = """请根据以下本月各周的总结，生成月度报告：

{weekly_summaries}

请输出：
# {month} 月度总结

## 月度概况
- 服务周数：{week_count}

## 知识库更新建议
（建议纳入正式知识库的内容）

## 常见问题 TOP5
（本月高频问题）

## 持续优化方向
（基于月度趋势的建议）"""


class KnowledgeSummaryScheduler:
    """
    层级知识总结调度器
    
    调度规则：
    - 小时总结：工作时间 9-18 点每整点
    - 日总结：每天 18:30
    - 周总结：每周日 23:00
    - 月总结：每月最后一天 23:30
    """
    
    def __init__(
        self,
        settings: Settings,
        session_manager: SessionManager,
        summary_base_dir: Path,
    ):
        self.settings = settings
        self.session_manager = session_manager
        self.summary_base_dir = summary_base_dir
        
        # 目录结构
        self.hourly_dir = summary_base_dir / "hourly"
        self.daily_dir = summary_base_dir / "daily"
        self.weekly_dir = summary_base_dir / "weekly"
        self.monthly_dir = summary_base_dir / "monthly"
        
        # 确保目录存在
        for d in [self.hourly_dir, self.daily_dir, self.weekly_dir, self.monthly_dir]:
            d.mkdir(parents=True, exist_ok=True)
        
        self.scheduler: Optional[AsyncIOScheduler] = None
        self._llm: Optional[OpenAICompatLLM] = None
    
    def _get_llm(self) -> OpenAICompatLLM:
        """获取用于总结的 LLM"""
        if self._llm is None:
            # 优先使用 doubao，否则用 qwen
            for model_name in ["doubao", "qwen"]:
                config = self.settings.get_model_config(model_name)
                if config and config.is_valid():
                    self._llm = OpenAICompatLLM(
                        api_key=config.api_key,
                        base_url=config.api_base,  # 修复：参数名是 base_url
                        model=config.model,
                    )
                    break
            
            if self._llm is None:
                raise RuntimeError("没有可用的 LLM 配置用于总结")
        
        return self._llm
    
    def _collect_recent_conversations(self, hours: int = 1) -> list[str]:
        """收集最近 N 小时的对话"""
        conversations = []
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        for session in self.session_manager._sessions.values():
            if not session.messages:
                continue
            
            if session.last_active < cutoff_time:
                continue
            
            conv_lines = [f"【用户: {session.user_id}】"]
            for msg in session.messages:
                role = "用户" if msg.role.value == "user" else "助手"
                content = msg.content[:300]
                conv_lines.append(f"{role}: {content}")
            
            conversations.append("\n".join(conv_lines))
        
        return conversations
    
    async def run_morning_summary(self) -> Optional[str]:
        """
        上午总结（12:00 触发，总结 9:00-12:00 的对话）
        """
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        
        logger.info(f"[层级总结] 开始 {today} 上午总结...")
        
        try:
            # 收集上午 3 小时的对话（9:00-12:00）
            conversations = self._collect_recent_conversations(hours=3)
            
            if not conversations:
                logger.info("[层级总结] 上午无对话，跳过")
                return None
            
            all_convs = "\n\n---\n\n".join(conversations)
            prompt = MORNING_SUMMARY_PROMPT.format(conversations=all_convs)
            
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            messages = [Message(role=MessageRole.USER, content=prompt)]
            summary = await llm.chat(messages)
            
            # 保存到 morning 目录
            morning_dir = self.summary_base_dir / "morning"
            morning_dir.mkdir(parents=True, exist_ok=True)
            
            filename = f"{today}_morning.md"
            summary_file = morning_dir / filename
            
            content = f"# {today} 上午总结\n\n{summary}"
            summary_file.write_text(content, encoding="utf-8")
            
            logger.info(f"[层级总结] 上午总结已保存: {filename}")
            return summary
            
        except Exception as e:
            logger.warning(f"[层级总结] 上午总结失败: {e}")
            return None
    
    async def run_daily_summary(self) -> Optional[str]:
        """
        全天总结（17:00 触发，总结全天对话，并删除当天上午总结）
        """
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        
        logger.info(f"[层级总结] 开始 {today} 全天总结...")
        
        try:
            # 收集全天对话（约 8 小时：9:00-17:00）
            conversations = self._collect_recent_conversations(hours=8)
            
            if not conversations:
                logger.info("[层级总结] 今日无对话，跳过")
                return None
            
            all_convs = "\n\n---\n\n".join(conversations)
            prompt = DAILY_SUMMARY_PROMPT.format(
                conversations=all_convs,
                count=len(conversations),
            )
            
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            messages = [Message(role=MessageRole.USER, content=prompt)]
            summary = await llm.chat(messages)
            
            # 保存日总结
            filename = f"{today}.md"
            summary_file = self.daily_dir / filename
            
            content = f"# {today} 每日总结\n\n生成时间: {now.strftime('%H:%M:%S')}\n\n{summary}"
            summary_file.write_text(content, encoding="utf-8")
            
            # 删除当天的上午总结文件（全天总结已包含所有内容）
            morning_dir = self.summary_base_dir / "morning"
            morning_file = morning_dir / f"{today}_morning.md"
            if morning_file.exists():
                morning_file.unlink()
                logger.info(f"[层级总结] 已删除上午总结: {today}_morning.md")
            
            logger.info(f"[层级总结] 全天总结已保存: {filename}")
            return summary
            
        except Exception as e:
            logger.warning(f"[层级总结] 全天总结失败: {e}")
            return None
    
    async def run_weekly_summary(self) -> Optional[str]:
        """
        每周总结（合并本周的日总结）
        """
        now = datetime.now()
        # 计算本周的日期范围
        week_start = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
        week_end = now.strftime("%Y-%m-%d")
        week_num = now.strftime("%Y-W%W")
        
        logger.info(f"[层级总结] 开始 {week_num} 周总结...")
        
        try:
            # 读取本周的日总结（最近 7 天）
            daily_files = []
            for i in range(7):
                date = (now - timedelta(days=i)).strftime("%Y-%m-%d")
                f = self.daily_dir / f"{date}.md"
                if f.exists():
                    daily_files.append(f)
            
            if not daily_files:
                logger.info("[层级总结] 本周无日总结，跳过")
                return None
            
            daily_summaries = []
            for f in sorted(daily_files):
                content = f.read_text(encoding="utf-8")
                daily_summaries.append(content)
            
            all_daily = "\n\n---\n\n".join(daily_summaries)
            prompt = WEEKLY_SUMMARY_PROMPT.format(
                daily_summaries=all_daily,
                week_range=f"{week_start} ~ {week_end}",
                day_count=len(daily_files),
            )
            
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            messages = [Message(role=MessageRole.USER, content=prompt)]
            summary = await llm.chat(messages)
            
            # 保存周总结
            filename = f"{week_num}.md"
            summary_file = self.weekly_dir / filename
            
            content = f"# {week_num} 周总结 ({week_start} ~ {week_end})\n\n{summary}"
            summary_file.write_text(content, encoding="utf-8")
            
            # 删除本周的日总结文件
            for f in daily_files:
                f.unlink()
            
            logger.info(f"[层级总结] 周总结已保存: {filename}，已清理 {len(daily_files)} 个日总结")
            return summary
            
        except Exception as e:
            logger.warning(f"[层级总结] 周总结失败: {e}")
            return None
    
    async def run_monthly_summary(self) -> Optional[str]:
        """
        每月总结（合并本月的周总结）
        """
        now = datetime.now()
        month = now.strftime("%Y-%m")
        
        logger.info(f"[层级总结] 开始 {month} 月总结...")
        
        try:
            # 读取本月的周总结
            weekly_files = list(self.weekly_dir.glob(f"{now.year}-W*.md"))
            # 过滤本月的周
            this_month_files = []
            for f in weekly_files:
                # 简单判断：文件名包含本月
                if f.stem.startswith(f"{now.year}-W"):
                    this_month_files.append(f)
            
            if not this_month_files:
                logger.info("[层级总结] 本月无周总结，跳过")
                return None
            
            weekly_summaries = []
            for f in sorted(this_month_files):
                content = f.read_text(encoding="utf-8")
                weekly_summaries.append(content)
            
            all_weekly = "\n\n---\n\n".join(weekly_summaries)
            prompt = MONTHLY_SUMMARY_PROMPT.format(
                weekly_summaries=all_weekly,
                month=month,
                week_count=len(this_month_files),
            )
            
            llm = self._get_llm()
            from ..llm.base import Message, MessageRole
            messages = [Message(role=MessageRole.USER, content=prompt)]
            summary = await llm.chat(messages)
            
            # 保存月总结
            filename = f"{month}.md"
            summary_file = self.monthly_dir / filename
            
            content = f"# {month} 月度总结\n\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n{summary}"
            summary_file.write_text(content, encoding="utf-8")
            
            # 月总结永久保留，但清理本月的周总结
            for f in this_month_files:
                f.unlink()
            
            logger.info(f"[层级总结] 月总结已保存: {filename}，已清理 {len(this_month_files)} 个周总结")
            return summary
            
        except Exception as e:
            logger.warning(f"[层级总结] 月总结失败: {e}")
            return None
    
    def start(self) -> None:
        """启动定时调度器"""
        if self.scheduler is not None:
            logger.warning("[层级总结] 调度器已启动")
            return
        
        self.scheduler = AsyncIOScheduler()
        
        # 上午总结：每天 12:00（总结 9:00-12:00 的对话）
        self.scheduler.add_job(
            self.run_morning_summary,
            CronTrigger(hour=12, minute=0),
            id="morning_summary",
            name="上午总结",
            replace_existing=True,
        )
        
        # 全天总结：每天 17:00（总结全天对话，并删除上午总结）
        self.scheduler.add_job(
            self.run_daily_summary,
            CronTrigger(hour=17, minute=0),
            id="daily_summary",
            name="全天总结",
            replace_existing=True,
        )
        
        # 周总结：每周日 23:00
        self.scheduler.add_job(
            self.run_weekly_summary,
            CronTrigger(day_of_week="sun", hour=23, minute=0),
            id="weekly_summary",
            name="每周总结",
            replace_existing=True,
        )
        
        # 月总结：每月最后一天 23:30
        self.scheduler.add_job(
            self.run_monthly_summary,
            CronTrigger(day="last", hour=23, minute=30),
            id="monthly_summary",
            name="每月总结",
            replace_existing=True,
        )
        
        self.scheduler.start()
        logger.info("[层级总结] 调度器已启动")
        logger.info("  - 上午总结: 每天 12:00")
        logger.info("  - 全天总结: 每天 17:00")
        logger.info("  - 周总结: 每周日 23:00")
        logger.info("  - 月总结: 每月最后一天 23:30")
    
    def stop(self) -> None:
        """停止调度器"""
        if self.scheduler:
            self.scheduler.shutdown()
            self.scheduler = None
            logger.info("[层级总结] 调度器已停止")
    
    async def run_now(self, level: str = "hourly") -> Optional[str]:
        """立即执行指定级别的总结（用于测试）"""
        if level == "hourly":
            return await self.run_hourly_summary()
        elif level == "daily":
            return await self.run_daily_summary()
        elif level == "weekly":
            return await self.run_weekly_summary()
        elif level == "monthly":
            return await self.run_monthly_summary()
        return None
