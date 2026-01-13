"""
Enterprise Support Agent - NoneBot Plugin

Listens to IM platform messages, processes them through the AI agent, and replies.
Supports message buffering, Markdown to plain text conversion, user isolation by group nickname,
staff recognition, and human-assisted query workflow.
"""

import asyncio
import re
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from nonebot import on_message, on_request, get_driver, get_bot
from nonebot.adapters.onebot.v11 import (
    Bot,
    GroupMessageEvent,
    PrivateMessageEvent,
    FriendRequestEvent,
    Message,
    MessageSegment,
)
from nonebot.rule import to_me
from nonebot.log import logger

from ...config import get_settings
from ...llm.base import ImageData
from ...utils.text_formatter import clean_response_for_qq
from ...utils.file_extractor import extract_text_from_file, get_supported_extensions
from ...context.pending_queries import PendingQueryManager, PendingQuery, QueryStatus
from ..agent import CustomerServiceAgent, ResponseMode


# ==================== 消息缓冲器 ====================

@dataclass
class BufferedMessage:
    """缓冲的消息"""
    content: str
    images: list[ImageData] = field(default_factory=list)
    image_urls: list[str] = field(default_factory=list)  # 原始图片 URL
    timestamp: datetime = field(default_factory=datetime.now)
    is_staff_reply: bool = False
    staff_nickname: str = ""


@dataclass
class UserBuffer:
    """单个用户的消息缓冲区"""
    user_nickname: str
    user_id: str
    group_id: int
    bot: Bot
    messages: list[BufferedMessage] = field(default_factory=list)
    timer_handle: Optional[asyncio.TimerHandle] = None
    has_staff_reply: bool = False
    
    def add_message(
        self,
        content: str,
        images: list[ImageData] | None = None,
        image_urls: list[str] | None = None,  # 原始图片 URL
        is_staff_reply: bool = False,
        staff_nickname: str = "",
    ) -> None:
        self.messages.append(BufferedMessage(
            content=content,
            images=images or [],
            image_urls=image_urls or [],
            is_staff_reply=is_staff_reply,
            staff_nickname=staff_nickname,
        ))
        if is_staff_reply:
            self.has_staff_reply = True
    
    def get_combined_content(self) -> tuple[str, list[ImageData], list[str], bool]:
        """返回 (合并文本, 图片数据, 图片URL, 是否有客服回复)"""
        parts = []
        all_images = []
        all_image_urls = []
        
        for msg in self.messages:
            if msg.content.strip():
                if msg.is_staff_reply:
                    parts.append(f"【客服 {msg.staff_nickname} 回复】{msg.content}")
                else:
                    parts.append(msg.content)
            all_images.extend(msg.images)
            all_image_urls.extend(msg.image_urls)
        
        return "\n".join(parts), all_images, all_image_urls, self.has_staff_reply
    
    def clear(self) -> None:
        self.messages.clear()
        self.has_staff_reply = False
        if self.timer_handle:
            self.timer_handle.cancel()
        self.timer_handle = None


# 全局状态
_user_buffers: dict[str, UserBuffer] = {}
_agent: CustomerServiceAgent | None = None
_pending_query_manager: PendingQueryManager | None = None
_summary_scheduler = None
_recovery_handler = None
_bot_instance: Bot | None = None


def get_agent() -> CustomerServiceAgent:
    global _agent
    if _agent is None:
        settings = get_settings()
        _agent = CustomerServiceAgent(settings)
    return _agent


def get_query_manager() -> PendingQueryManager:
    global _pending_query_manager
    if _pending_query_manager is None:
        settings = get_settings()
        _pending_query_manager = PendingQueryManager(
            reminder_interval_minutes=settings.manual_query_reminder_minutes,
            manual_query_qq_list=settings.manual_query_qq_list,
        )
    return _pending_query_manager


def _make_buffer_key(group_id: int, user_id: int) -> str:
    """生成缓冲 key（使用 QQ 号确保唯一性）"""
    return f"{group_id}_{user_id}"


def _get_user_nickname(event: GroupMessageEvent) -> str:
    if event.sender.card:
        return event.sender.card
    if event.sender.nickname:
        return event.sender.nickname
    return str(event.user_id)


def _is_staff_member(user_id: int) -> bool:
    settings = get_settings()
    return user_id in settings.staff_qq_list


def _is_manual_query_qq(user_id: int) -> bool:
    """检查是否是人工查询 QQ"""
    settings = get_settings()
    return user_id in settings.manual_query_qq_list


# ==================== 消息发送辅助函数 ====================

async def send_private_message(user_id: int, message: str) -> None:
    """发送私信"""
    global _bot_instance
    if _bot_instance:
        await _bot_instance.send_private_msg(user_id=user_id, message=message)


async def send_group_at_message(group_id: int, user_qq: str, message: str) -> None:
    """发送群消息并 @ 用户"""
    global _bot_instance
    if _bot_instance:
        reply = MessageSegment.at(user_qq) + " " + message
        await _bot_instance.send_group_msg(group_id=group_id, message=reply)


async def send_private_image(user_id: int, image_url: str) -> None:
    """发送私信图片"""
    global _bot_instance
    if _bot_instance:
        await _bot_instance.send_private_msg(
            user_id=user_id, 
            message=MessageSegment.image(image_url)
        )


async def _reply_to_customer_with_images(
    bot: Bot,
    group_id: int,
    user_qq: str,
    text_content: str,
    image_urls: list[str] = None,
) -> None:
    """
    回复客户，支持文字和图片
    
    Args:
        bot: Bot 实例
        group_id: 群号（-1 表示私信）
        user_qq: 用户 QQ
        text_content: 文字内容
        image_urls: 图片 URL 列表
    """
    from ...utils.text_formatter import clean_response_for_qq
    
    clean_text = clean_response_for_qq(text_content)
    
    # 私信场景（group_id = -1）
    if group_id == -1:
        message = Message()
        message += clean_text
        if image_urls:
            for url in image_urls:
                message += MessageSegment.image(url)
        await bot.send_private_msg(user_id=int(user_qq), message=message)
        logger.info(f"[回复] 已发送私信回复给 {user_qq}，包含 {len(image_urls) if image_urls else 0} 张图片")
        return
    
    # 群消息场景
    message = Message()
    message += MessageSegment.at(user_qq)
    message += " " + clean_text
    
    # 添加图片
    if image_urls:
        for url in image_urls:
            message += MessageSegment.image(url)
    
    await bot.send_group_msg(group_id=group_id, message=message)
    logger.info(f"[回复] 已发送群回复给 {user_qq}，包含 {len(image_urls) if image_urls else 0} 张图片")


# ==================== 学习记录辅助函数 ====================

async def _save_correction_from_review(
    query,  # PendingQuery
    original_response: str,
    review_feedback: str,
    reviewer_qq: int,
) -> None:
    """
    保存审核纠错记录到 corrections.md
    
    当人工审核员提供修改意见时，将其作为纠错记录保存，
    供智能体后续学习避免同类错误。
    """
    from datetime import datetime
    settings = get_settings()
    corrections_file = settings.project_root / "data" / "corrections.md"
    
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        
        # 构建纠错记录
        correction_entry = f"""
## 纠错（审核反馈）
- 添加时间：{timestamp}
- 添加人：QQ {reviewer_qq}
- 客户：{query.user_nickname} (群 {query.group_id})

### 客户问题
{query.original_question[:200]}

### 原回复（有误）
{original_response[:300]}

### 审核意见
{review_feedback}

---
"""
        
        # 追加到文件
        current_content = corrections_file.read_text(encoding="utf-8")
        corrections_file.write_text(current_content + correction_entry, encoding="utf-8")
        
        logger.info(f"[经验学习] 已保存纠错记录: 查询 [{query.id}]")
        
    except Exception as e:
        logger.warning(f"[经验学习] 保存纠错记录失败: {e}")


async def _save_qa_record(query) -> None:
    """
    保存完整问答记录到 learned_qa 目录
    
    当审核通过后，将完整的问答闭环保存，
    供层级总结调度器后续汇总学习。
    """
    from datetime import datetime
    settings = get_settings()
    
    # 确保目录存在
    qa_dir = settings.project_root / "data" / "learned_qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        timestamp = datetime.now()
        date_str = timestamp.strftime("%Y-%m-%d")
        time_str = timestamp.strftime("%H:%M:%S")
        
        # 构建问答记录
        qa_record = f"""## 问答记录 [{query.id}]

**时间**：{date_str} {time_str}
**客户**：{query.user_nickname} (群 {query.group_id})

### 问题
{query.original_question}

### 查询过程
{query.query_request[:500] if query.query_request else '无'}

### 人工回复
{chr(10).join(query.human_responses[:3]) if query.human_responses else '无'}

### 最终回复
{query.prepared_response}

---
"""
        
        # 按日期保存到文件
        qa_file = qa_dir / f"{date_str}.md"
        
        if qa_file.exists():
            current_content = qa_file.read_text(encoding="utf-8")
            qa_file.write_text(current_content + qa_record, encoding="utf-8")
        else:
            header = f"# {date_str} 问答记录\n\n> 来自人工审核通过的问答闭环记录\n\n"
            qa_file.write_text(header + qa_record, encoding="utf-8")
        
        logger.info(f"[经验学习] 已保存问答记录: 查询 [{query.id}]")
        
    except Exception as e:
        logger.warning(f"[经验学习] 保存问答记录失败: {e}")


async def _handle_feedback_message(bot: Bot, sender_qq: int, message: str, image_urls: list[str] = None) -> None:
    """处理人工反馈消息（经过 LLM 整理后保存）"""
    from ...knowledge.feedback_handler import FeedbackHandler, FeedbackType
    
    settings = get_settings()
    handler = FeedbackHandler(
        redlines_file=settings.project_root / "data" / "redlines.md",
        human_experience_file=settings.project_root / "data" / "human_experience.md",
    )
    
    # 先解析基本信息
    feedback = handler.parse_feedback(message, source_qq=sender_qq)
    
    if not feedback:
        await bot.send_private_msg(
            user_id=sender_qq,
            message="❌ 无法解析反馈格式，请输入 帮助 查看正确格式",
        )
        return
    
    # 通知用户正在处理
    await bot.send_private_msg(
        user_id=sender_qq,
        message="⏳ 正在分析和整理您的反馈...",
    )
    
    # 使用 LLM 整理反馈内容
    try:
        agent = get_agent()
        llm = agent._get_llm()
        
        # 下载图片（如果有）
        images_data = []
        if image_urls:
            import httpx
            async with httpx.AsyncClient(timeout=30) as client:
                for url in image_urls:
                    try:
                        resp = await client.get(url)
                        if resp.status_code == 200:
                            content_type = resp.headers.get("content-type", "image/png")
                            images_data.append(ImageData(data=resp.content, mime_type=content_type))
                    except Exception as e:
                        logger.warning(f"[人工反馈] 下载图片失败: {e}")
        
        # 构建 LLM 提示词
        type_map = {
            FeedbackType.REDLINE: ("红线规则", "智能体绝对不能做的事"),
            FeedbackType.CORRECTION: ("纠正规则", "修正智能体之前的错误回答"),
            FeedbackType.EXPERIENCE: ("经验知识", "有用的业务经验或知识点"),
        }
        type_name, type_desc = type_map.get(feedback.type, ("反馈", ""))
        
        image_hint = f"\n\n【重要】用户还提供了 {len(images_data)} 张截图，请仔细分析图片内容！" if images_data else ""
        
        prompt = f"""请帮我整理以下人工反馈，生成规范的知识条目。

反馈类型：{type_name}（{type_desc}）

用户原始输入：
{message}{image_hint}

请生成以下格式的知识条目：

标题：[简洁明确的标题，10-20字]
场景：[什么情况下适用，1-2句话]
要点：[核心内容，如果是纠正类型则写"错误：xxx，正确：xxx"的格式]
注意：[可选，其他需要注意的事项]

请直接输出整理后的内容，不要加其他说明。"""

        from ...llm.base import Message, MessageRole
        messages = [Message(role=MessageRole.USER, content=prompt, images=images_data)]
        llm_response = await llm.chat(messages)
        
        # 解析 LLM 响应，提取结构化内容
        formatted_content = _parse_llm_feedback_response(llm_response, feedback)
        
        # 保存整理后的内容
        success = handler.save_formatted_feedback(feedback, formatted_content)
        
        if success:
            await bot.send_private_msg(
                user_id=sender_qq,
                message=f"✅ {type_name}已保存\n\n{formatted_content}\n\n感谢您的反馈！智能体将在下次启动时加载更新。",
            )
            logger.info(f"[人工反馈] 已保存 {type_name}")
        else:
            await bot.send_private_msg(
                user_id=sender_qq,
                message="❌ 反馈保存失败，请稍后重试",
            )
            
    except Exception as e:
        logger.exception(f"[人工反馈] LLM 处理失败: {e}")
        # 降级：直接保存原始内容
        success = handler.save_feedback(feedback)
        if success:
            await bot.send_private_msg(
                user_id=sender_qq,
                message=f"✅ 反馈已保存（原始格式）\n标题：{feedback.title}",
            )
        else:
            await bot.send_private_msg(
                user_id=sender_qq,
                message="❌ 反馈保存失败",
            )


def _parse_llm_feedback_response(response: str, feedback) -> str:
    """解析 LLM 整理后的反馈内容"""
    # 直接返回 LLM 整理的内容
    return response.strip()


async def _send_feedback_help(bot: Bot, sender_qq: int) -> None:
    """发送反馈和命令帮助信息"""
    help_message = """📝 命令帮助
━━━━━━━━━━━━━━━━━━
【反馈命令】
#红线 [问题描述]
  说明：智能体绝对不能做的事

#纠正 [错误回答]
  正确：添加正确答案

#经验 [场景描述]
  要点：关键知识点

━━━━━━━━━━━━━━━━━━
【管理命令】
重置 - 重置人工查询队列

#清空群 群号
  例如：#清空群 984477100
  清空指定群的所有会话历史

#清空用户 群号 QQ号
  例如：#清空用户 984477100 12345678
  清空指定用户的会话历史

━━━━━━━━━━━━━━━━━━
示例：
#红线 不要告诉客户初始密码
#清空群 984477100"""
    
    await bot.send_private_msg(
        user_id=sender_qq,
        message=help_message,
    )


async def _handle_clear_group(bot: Bot, sender_qq: int, group_id: int) -> None:
    """处理清空群命令"""
    try:
        agent = get_agent()
        if agent.session_storage:
            count = agent.session_storage.delete_group_sessions(group_id)
            
            # 同时清除内存中的会话
            keys_to_remove = [
                key for key in agent.session_manager._sessions.keys()
                if key.startswith(f"{group_id}_")
            ]
            for key in keys_to_remove:
                del agent.session_manager._sessions[key]
            
            await bot.send_private_msg(
                user_id=sender_qq,
                message=f"✅ 已清空群 {group_id} 的 {count} 个会话\n（内存缓存 {len(keys_to_remove)} 个）",
            )
            logger.info(f"[清空] 已清空群 {group_id} 的会话")
        else:
            await bot.send_private_msg(
                user_id=sender_qq,
                message="❌ 会话存储未初始化",
            )
    except Exception as e:
        logger.exception(f"[清空] 清空群会话失败: {e}")
        await bot.send_private_msg(
            user_id=sender_qq,
            message=f"❌ 清空失败: {e}",
        )


async def _handle_clear_user(bot: Bot, sender_qq: int, group_id: int, user_id: str) -> None:
    """处理清空用户命令"""
    try:
        agent = get_agent()
        if agent.session_storage:
            success = agent.session_storage.delete_user_session(group_id, user_id)
            
            # 同时清除内存中的会话
            key = f"{group_id}_{user_id}"
            if key in agent.session_manager._sessions:
                del agent.session_manager._sessions[key]
            
            if success:
                await bot.send_private_msg(
                    user_id=sender_qq,
                    message=f"✅ 已清空群 {group_id} 用户 {user_id} 的会话",
                )
                logger.info(f"[清空] 已清空用户 {group_id}_{user_id} 的会话")
            else:
                await bot.send_private_msg(
                    user_id=sender_qq,
                    message=f"⚠️ 未找到群 {group_id} 用户 {user_id} 的会话",
                )
        else:
            await bot.send_private_msg(
                user_id=sender_qq,
                message="❌ 会话存储未初始化",
            )
    except Exception as e:
        logger.exception(f"[清空] 清空用户会话失败: {e}")
        await bot.send_private_msg(
            user_id=sender_qq,
            message=f"❌ 清空失败: {e}",
        )


# ==================== 消息处理 ====================

def _build_query_context(session, current_content: str, user_nickname: str) -> str:
    """
    从会话中构建完整的查询上下文
    
    提取最近的对话历史（最多 5 轮），让人工能理解完整的问题背景。
    
    Args:
        session: 用户会话对象
        current_content: 当前消息内容
        user_nickname: 用户昵称
        
    Returns:
        格式化的对话上下文字符串
    """
    from ...llm.base import MessageRole
    
    context_parts = []
    
    # 获取最近的消息（最多取最近 10 条，包含用户和助手的对话）
    recent_messages = session.messages[-10:] if session.messages else []
    
    if len(recent_messages) <= 1:
        # 没有历史对话，只返回当前消息
        return current_content[:500]
    
    # 构建对话历史
    context_parts.append("【近期对话】")
    
    for msg in recent_messages[:-1]:  # 排除最后一条（就是 current_content）
        if msg.role == MessageRole.USER:
            # 提取用户消息的核心内容，去掉前缀
            text = msg.content
            if "【来自：" in text:
                text = text.split("】", 1)[-1].strip()
            context_parts.append(f"客户：{text[:150]}{'...' if len(text) > 150 else ''}")
        elif msg.role == MessageRole.ASSISTANT:
            # 提取助手回复的核心部分（去掉很长的回复）
            text = msg.content
            if len(text) > 100:
                text = text[:100] + "..."
            context_parts.append(f"智能体：{text}")
    
    # 添加当前消息
    context_parts.append(f"\n【当前消息】\n{current_content[:300]}")
    
    return "\n".join(context_parts)

async def process_and_reply(
    bot: Bot,
    group_id: int,
    user_id: int,  # QQ 号（整数）
    user_nickname: str,
    content: str,
    images: list[ImageData],
    image_urls: list[str] = None,  # 原始图片 URL，用于转发给人工
    has_staff_reply: bool = False,
) -> None:
    """处理消息并回复"""
    agent = get_agent()
    settings = get_settings()
    query_manager = get_query_manager()
    image_urls = image_urls or []
    
    # 使用 QQ 号字符串作为会话标识
    user_id_str = str(user_id)
    
    try:
        # 检查用户是否有待处理的人工查询（避免重复发送"稳住"消息）
        if query_manager.has_pending_query_for_user(group_id, user_id):
            logger.info(f"[跳过] 用户 {user_nickname} 有待处理的人工查询，仅更新上下文")
            await agent.update_context_only(
                group_id=group_id,
                user_id=user_id_str,
                content=content,
                images=images,
            )
            return
        
        if has_staff_reply:
            logger.info(f"[跳过] 已有客服回复，智能体不再重复回答: user={user_nickname}")
            await agent.update_context_only(
                group_id=group_id,
                user_id=user_id_str,
                content=content,
                images=images,
            )
            return
        
        content_with_context = f"【来自：{user_nickname}】\n{content}"
        
        logger.info(f"[处理] 开始调用 LLM: group={group_id}, user={user_nickname}")
        
        response = await agent.process_message(
            group_id=group_id,
            user_id=user_id_str,  # 使用 QQ 号
            content=content_with_context,
            images=images,
        )
        
        logger.info(f"[处理] LLM 返回: mode={response.mode}, model={response.model_used}")
        
        clean_content = clean_response_for_qq(response.content)
        
        if response.mode == ResponseMode.DIRECT_REPLY:
            reply_message = MessageSegment.at(user_id) + " " + clean_content
            await bot.send_group_msg(group_id=group_id, message=reply_message)
            logger.info(f"[处理] 已发送群回复 @{user_nickname}")
            
        elif response.mode == ResponseMode.INTERNAL_COMMAND:
            # 人工查询模式
            logger.info(f"[人工查询] 检测到内部指令，启动人工查询流程")
            
            # 1. 发送"稳住"消息给客户
            hold_message = await agent.generate_hold_message(content)
            hold_reply = MessageSegment.at(user_id) + " " + clean_response_for_qq(hold_message)
            await bot.send_group_msg(group_id=group_id, message=hold_reply)
            logger.info(f"[人工查询] 已发送稳住消息给 {user_nickname}")
            
            # 2. 获取最近的对话上下文，构建更完整的原始问题描述
            session = agent.session_manager.get_session(group_id, user_id_str)
            recent_context = _build_query_context(session, content, user_nickname)
            
            # 3. 创建查询任务并发送给人工（包含完整上下文和图片）
            await query_manager.create_query(
                group_id=group_id,
                user_nickname=user_nickname,
                user_qq=user_id,
                original_question=recent_context,  # 使用完整上下文
                query_request=response.content,
                customer_image_urls=image_urls,
            )
                
        elif response.mode == ResponseMode.BOUNDARY:
            reply_message = MessageSegment.at(user_id) + " " + clean_content
            await bot.send_group_msg(group_id=group_id, message=reply_message)
            logger.info(f"[处理] 已发送边界回复 @{user_nickname}")
        
        if response.warning:
            logger.warning(f"安全警告 [{group_id}/{user_nickname}]: {response.warning}")
            
    except Exception as e:
        logger.exception(f"处理消息失败: {e}")


def _schedule_buffer_processing(key: str, buffer: UserBuffer) -> None:
    settings = get_settings()
    buffer_seconds = settings.message_buffer_seconds
    
    if buffer.timer_handle:
        buffer.timer_handle.cancel()
    
    def callback():
        asyncio.create_task(_process_buffer(key))
    
    loop = asyncio.get_event_loop()
    buffer.timer_handle = loop.call_later(buffer_seconds, callback)


async def _process_buffer(key: str) -> None:
    buffer = _user_buffers.get(key)
    if not buffer or not buffer.messages:
        return
    
    combined_content, combined_images, combined_image_urls, has_staff_reply = buffer.get_combined_content()
    bot = buffer.bot
    group_id = buffer.group_id
    user_id = buffer.user_id
    user_nickname = buffer.user_nickname
    
    buffer.clear()
    del _user_buffers[key]
    
    logger.info(f"[缓冲] 处理合并消息: key={key}, has_staff_reply={has_staff_reply}, image_urls={len(combined_image_urls)}")
    
    if combined_content.strip():
        await process_and_reply(
            bot=bot,
            group_id=group_id,
            user_id=user_id,
            user_nickname=user_nickname,
            content=combined_content,
            images=combined_images,
            image_urls=combined_image_urls,  # 传递图片 URL
            has_staff_reply=has_staff_reply,
        )


# ==================== NoneBot 消息处理器 ====================

group_message_handler = on_message(priority=10, block=False)
private_message_handler = on_message(priority=10, block=False)
friend_request_handler = on_request(priority=5, block=False)


@friend_request_handler.handle()
async def handle_friend_request(bot: Bot, event: FriendRequestEvent):
    """自动通过好友请求"""
    try:
        await event.approve(bot)
        logger.info(f"[好友] 自动通过好友请求: QQ {event.user_id}")
    except Exception as e:
        logger.warning(f"[好友] 通过好友请求失败: {e}")


@group_message_handler.handle()
async def handle_group_message(bot: Bot, event: GroupMessageEvent):
    """处理群消息"""
    global _bot_instance
    _bot_instance = bot
    
    settings = get_settings()
    sender_nickname = _get_user_nickname(event)
    sender_qq = event.user_id
    
    logger.info(f"[收到] 群消息: group={event.group_id}, qq={sender_qq}, nickname={sender_nickname}")
    
    if event.group_id not in settings.qq_groups:
        logger.debug(f"[忽略] 群 {event.group_id} 不在白名单中")
        return
    
    if str(sender_qq) == str(bot.self_id):
        return
    
    is_staff = _is_staff_member(sender_qq)
    
    text_content = ""
    images: list[ImageData] = []
    image_urls: list[str] = []  # 保存图片 URL，用于转发给人工
    at_target_qq = None
    
    for seg in event.message:
        if seg.type == "text":
            text_content += seg.data.get("text", "")
        elif seg.type == "at":
            at_target_qq = seg.data.get("qq")
        elif seg.type == "image":
            image_url = seg.data.get("url", "")
            if image_url:
                image_urls.append(image_url)  # 保存 URL
                try:
                    import httpx
                    async with httpx.AsyncClient(timeout=30) as client:
                        resp = await client.get(image_url)
                        if resp.status_code == 200:
                            content_type = resp.headers.get("content-type", "image/jpeg")
                            images.append(ImageData(data=resp.content, mime_type=content_type))
                            logger.info(f"[下载] 图片下载成功: {len(resp.content)} bytes")
                except Exception as e:
                    logger.warning(f"下载图片失败: {e}")
        elif seg.type == "file":
            file_url = seg.data.get("url", "")
            file_name = seg.data.get("name", "unknown")
            supported_exts = get_supported_extensions()
            if any(file_name.lower().endswith(ext) for ext in supported_exts):
                try:
                    import httpx
                    async with httpx.AsyncClient(timeout=60) as client:
                        resp = await client.get(file_url)
                        if resp.status_code == 200:
                            file_text = extract_text_from_file(resp.content, file_name)
                            if file_text:
                                text_content += f"\n\n【附件：{file_name}】\n{file_text}"
                                logger.info(f"[下载] 文件下载并提取成功: {file_name}")
                except Exception as e:
                    logger.warning(f"下载文件失败 {file_name}: {e}")
        elif seg.type == "forward":
            # 合并转发消息：需要调用 API 获取内容
            forward_id = seg.data.get("id", "")
            logger.info(f"[合并转发] 检测到合并转发消息，id={forward_id}")
            logger.debug(f"[合并转发] 原始数据: {seg.data}")
            
            if forward_id:
                try:
                    # 调用 OneBot API 获取转发消息内容
                    forward_msg = await bot.get_forward_msg(message_id=forward_id)
                    logger.info(f"[合并转发] 获取转发消息成功")
                    
                    forward_texts = []
                    messages = forward_msg.get("messages", []) if isinstance(forward_msg, dict) else forward_msg
                    
                    if isinstance(messages, list):
                        for fwd_item in messages:
                            if isinstance(fwd_item, dict):
                                fwd_nickname = fwd_item.get("sender", {}).get("nickname", "未知")
                                fwd_content = fwd_item.get("content", "") or fwd_item.get("message", "")
                                
                                # 提取文本内容
                                if isinstance(fwd_content, str):
                                    forward_texts.append(f"[{fwd_nickname}]: {fwd_content}")
                                elif isinstance(fwd_content, list):
                                    for fwd_seg in fwd_content:
                                        if isinstance(fwd_seg, dict) and fwd_seg.get("type") == "text":
                                            fwd_text = fwd_seg.get("data", {}).get("text", "")
                                            if fwd_text:
                                                forward_texts.append(f"[{fwd_nickname}]: {fwd_text}")
                    
                    if forward_texts:
                        text_content += "\n\n【合并转发内容】\n" + "\n".join(forward_texts)
                        logger.info(f"[合并转发] 已提取 {len(forward_texts)} 条转发消息内容")
                    else:
                        text_content += "\n\n【合并转发消息，内容暂时无法解析】"
                        logger.warning(f"[合并转发] 转发消息内容提取失败，原始数据: {forward_msg}")
                        
                except Exception as e:
                    logger.warning(f"[合并转发] 获取转发消息失败: {e}")
                    text_content += "\n\n【合并转发消息，内容获取失败】"
            else:
                # 没有 id，尝试从 content 字段直接获取（某些协议端可能直接提供）
                forward_content = seg.data.get("content", [])
                if forward_content:
                    logger.info(f"[合并转发] 从 content 字段获取，包含 {len(forward_content)} 条消息")
                    # 原有处理逻辑...
                else:
                    logger.warning(f"[合并转发] 无法获取转发内容，原始数据: {seg.data}")
                    text_content += "\n\n【合并转发消息，请展开查看】"
    
    # 检测是否@机器人
    is_at_bot = at_target_qq and str(at_target_qq) == str(bot.self_id)
    
    # 如果消息没有文本和图片，但@了机器人，添加占位文本以便处理
    if not text_content.strip() and not images:
        if is_at_bot:
            # 用户纯@机器人，视为一种"追问"或"呼叫"
            text_content = "【用户@了机器人】"
            logger.info(f"[处理] 用户 {sender_nickname} 纯@机器人，视为追问")
        else:
            logger.debug(f"[忽略] 消息没有文本和图片")
            return
    
    # 客服消息处理
    if is_staff:
        logger.info(f"[客服] 识别到客服消息: {sender_nickname} (QQ: {sender_qq})")
        
        if at_target_qq:
            try:
                member_info = await bot.get_group_member_info(
                    group_id=event.group_id,
                    user_id=int(at_target_qq),
                )
                target_nickname = member_info.get("card") or member_info.get("nickname") or str(at_target_qq)
                
                key = _make_buffer_key(event.group_id, int(at_target_qq))
                
                if key not in _user_buffers:
                    _user_buffers[key] = UserBuffer(
                        user_nickname=target_nickname,
                        user_id=str(at_target_qq),
                        group_id=event.group_id,
                        bot=bot,
                    )
                
                buffer = _user_buffers[key]
                buffer.add_message(
                    content=text_content,
                    images=images,
                    is_staff_reply=True,
                    staff_nickname=sender_nickname,
                )
                
                _schedule_buffer_processing(key, buffer)
                
                logger.info(f"[客服] 客服回复已追加到用户 {target_nickname} 的上下文")
                return
                
            except Exception as e:
                logger.warning(f"获取被 @ 用户信息失败: {e}")
        
        logger.info(f"[客服] 客服消息未 @ 任何人，忽略")
        return
    
    # 普通用户消息
    logger.info(f"[缓冲] 添加消息: user={sender_nickname}, text={text_content[:30]}...")
    
    key = _make_buffer_key(event.group_id, sender_qq)
    
    if key not in _user_buffers:
        _user_buffers[key] = UserBuffer(
            user_nickname=sender_nickname,
            user_id=str(sender_qq),
            group_id=event.group_id,
            bot=bot,
        )
    
    buffer = _user_buffers[key]
    buffer.add_message(text_content, images, image_urls)  # 传递图片 URL
    
    _schedule_buffer_processing(key, buffer)
    
    logger.info(f"[缓冲] 消息已添加，等待 {settings.message_buffer_seconds} 秒后处理")


@private_message_handler.handle()
async def handle_private_message(bot: Bot, event: PrivateMessageEvent):
    """处理私信消息（人工查询回复、反馈、客户咨询）"""
    global _bot_instance
    _bot_instance = bot
    
    sender_qq = event.user_id
    
    # 如果是人工查询 QQ，走原有逻辑
    if _is_manual_query_qq(sender_qq):
        await _handle_manual_query_private_message(bot, event, sender_qq)
        return
    
    # 如果是客服 QQ，忽略（客服不需要机器人回复）
    if _is_staff_member(sender_qq):
        return
    
    # 其他情况：可能是客户私信咨询，处理客户私信
    await _handle_customer_private_message(bot, event, sender_qq)
    
async def _handle_manual_query_private_message(bot: Bot, event: PrivateMessageEvent, sender_qq: int) -> None:
    """处理来自人工查询 QQ 的私信"""
    # 提取纯文本和图片（用于反馈检测）
    raw_text = ""
    feedback_image_urls = []
    for seg in event.message:
        if seg.type == "text":
            raw_text += seg.data.get("text", "")
        elif seg.type == "image":
            img_url = seg.data.get("url", "")
            if img_url:
                feedback_image_urls.append(img_url)
    
    # 检查是否是反馈消息
    if raw_text.strip().startswith(("#红线", "#纠正", "#经验")):
        await _handle_feedback_message(bot, sender_qq, raw_text.strip(), feedback_image_urls)
        return
    
    # 检查是否请求帮助（支持更多格式）
    help_commands = ["#帮助", "#help", "?帮助", "帮助", "help", "?", "？"]
    if raw_text.strip().lower() in help_commands:
        await _send_feedback_help(bot, sender_qq)
        return
    
    # 检查是否是重置/取消命令
    reset_commands = ["#重置", "#reset", "重置", "reset", "取消", "cancel"]
    if raw_text.strip().lower() in reset_commands:
        query_manager = get_query_manager()
        query_manager.reset_state()
        await bot.send_private_msg(
            user_id=sender_qq,
            message="✅ 已重置人工查询队列状态",
        )
        logger.info("[人工查询] 收到重置命令，已重置队列状态")
        return
    
    # 检查是否是清空群命令
    import re
    clear_group_match = re.match(r'#?清空群\s*(\d+)', raw_text.strip())
    if clear_group_match:
        group_id = int(clear_group_match.group(1))
        await _handle_clear_group(bot, sender_qq, group_id)
        return
    
    # 检查是否是清空用户命令
    clear_user_match = re.match(r'#?清空用户\s*(\d+)\s+(\d+)', raw_text.strip())
    if clear_user_match:
        group_id = int(clear_user_match.group(1))
        user_id = clear_user_match.group(2)
        await _handle_clear_user(bot, sender_qq, group_id, user_id)
        return
    
    # ==================== 审核响应处理 ====================
    query_manager = get_query_manager()
    agent = get_agent()
    
    # 检查是否有等待审核的查询
    awaiting_review_query = query_manager.get_awaiting_review_query()
    if awaiting_review_query:
        query, is_approved, content = await query_manager.handle_review_response(
            sender_qq, raw_text.strip()
        )
        
        if query and is_approved:
            # 审核通过，发送给客户
            await _reply_to_customer_with_images(
                bot=bot,
                group_id=query.group_id,
                user_qq=query.user_qq,
                text_content=content,
                image_urls=query.prepared_image_urls,
            )
            query.close()
            
            await bot.send_private_msg(
                user_id=sender_qq,
                message=f"✅ 查询 [{query.id}] 审核通过，已发送给客户。",
            )
            logger.info(f"[人工审核] 查询 [{query.id}] 审核通过，已发送给客户 {query.user_nickname}")
            
            # 【学习】保存完整问答记录到 learned_qa 目录
            await _save_qa_record(query)
            
            return
            
        elif query and not is_approved:
            # 收到修改意见，重新生成回复
            await bot.send_private_msg(
                user_id=sender_qq,
                message=f"📝 收到修改意见，正在重新生成回复...",
            )
            
            # 【学习】保存纠错记录到 corrections.md
            await _save_correction_from_review(
                query=query,
                original_response=query.prepared_response,
                review_feedback=content,
                reviewer_qq=sender_qq,
            )
            
            # 调用 LLM 根据意见修改回复
            new_response = await agent.revise_customer_response(
                original_question=query.original_question,
                previous_response=query.prepared_response,
                review_feedback=content,
            )
            
            # 重新提交审核
            await query_manager.submit_for_review(
                query=query,
                prepared_response=new_response,
                prepared_image_urls=query.prepared_image_urls,
            )
            logger.info(f"[人工审核] 查询 [{query.id}] 已根据意见修改并重新提交审核")
            return
    
    # 提取消息内容（包括图片标注）
    text_content = ""
    has_image = False
    image_urls: list[str] = []
    for seg in event.message:
        if seg.type == "text":
            text_content += seg.data.get("text", "")
        elif seg.type == "image":
            has_image = True
            # 提取图片 URL
            img_url = seg.data.get("url", "")
            if img_url:
                image_urls.append(img_url)
    
    # 如果有图片，添加标注
    if has_image:
        text_content = f"[附带图片] {text_content}" if text_content.strip() else "[附带图片]"
    
    if not text_content.strip() and not image_urls:
        return
    
    logger.info(f"[人工查询] 收到人工回复: qq={sender_qq}, content={text_content[:50]}..., 图片={len(image_urls)}张")
    
    # 处理回复
    query_manager = get_query_manager()
    agent = get_agent()
    
    # 检查是否处于等待澄清状态
    if query_manager.is_waiting_clarification():
        # 作为澄清回复处理
        logger.info(f"[人工查询] 当前处于等待澄清状态，尝试匹配...")
        query = await query_manager.handle_clarification_response(sender_qq, text_content)
        
        if not query:
            # 还是无法匹配，继续等待（追问消息已在 handle_clarification_response 中发送）
            logger.info(f"[人工查询] 澄清回复仍无法匹配，继续等待")
            return
    else:
        # 常规回复处理
        query = await query_manager.handle_human_response(sender_qq, text_content, image_urls)
        
        if not query:
            # 无法匹配，追问消息已在 handle_human_response 中发送
            # 这里不需要发送额外提示
            logger.info(f"[人工查询] 无法自动匹配，已发送追问")
            return
    
    # 累积所有人工回复，综合评估
    all_responses = "\n".join(query.human_responses)
    
    # 下载人工发送的图片，转为 ImageData 供 LLM 分析
    human_images: list[ImageData] = []
    if query.human_image_urls:
        import httpx
        logger.info(f"[人工查询] 正在下载 {len(query.human_image_urls)} 张图片供 LLM 分析...")
        async with httpx.AsyncClient(timeout=30) as client:
            for img_url in query.human_image_urls:
                try:
                    resp = await client.get(img_url)
                    if resp.status_code == 200:
                        content_type = resp.headers.get("content-type", "image/png")
                        human_images.append(ImageData(data=resp.content, mime_type=content_type))
                        logger.info(f"[人工查询] 图片下载成功: {len(resp.content)} bytes")
                except Exception as e:
                    logger.warning(f"[人工查询] 下载图片失败: {e}")
    
    logger.info(f"[人工查询] 开始评估人工回复，文本长度={len(all_responses)}，图片数量={len(human_images)}")
    
    is_sufficient, final_reply = await agent.evaluate_human_response(
        original_question=query.original_question,
        query_request=query.query_request,
        human_response=all_responses,  # 使用累积的所有回复
        human_images=human_images,     # 传递图片给 LLM 分析
    )
    
    if is_sufficient:
        # 回复满足需求，提交审核（而不是直接发送给客户）
        await query_manager.submit_for_review(
            query=query,
            prepared_response=final_reply,
            prepared_image_urls=query.human_image_urls,
        )
        
        logger.info(f"[人工查询] 查询 [{query.id}] 已提交审核")
    else:
        # 需要更多信息，追问人工
        await query_manager.send_followup_to_humans(query, final_reply)
        
        logger.info(f"[人工查询] 信息不足，已追问人工")


async def _handle_customer_private_message(bot: Bot, event: PrivateMessageEvent, sender_qq: int) -> None:
    """处理客户私信咨询"""
    # 提取消息内容和图片
    text_content = ""
    images: list[ImageData] = []
    image_urls: list[str] = []
    
    for seg in event.message:
        if seg.type == "text":
            text_content += seg.data.get("text", "")
        elif seg.type == "image":
            img_url = seg.data.get("url", "")
            if img_url:
                image_urls.append(img_url)
                try:
                    import httpx
                    async with httpx.AsyncClient(timeout=30) as client:
                        resp = await client.get(img_url)
                        if resp.status_code == 200:
                            content_type = resp.headers.get("content-type", "image/jpeg")
                            images.append(ImageData(data=resp.content, mime_type=content_type))
                except Exception as e:
                    logger.warning(f"[客户私信] 下载图片失败: {e}")
    
    if not text_content.strip() and not images:
        return
    
    logger.info(f"[客户私信] 收到客户私信: qq={sender_qq}, content={text_content[:50]}...")
    
    agent = get_agent()
    query_manager = get_query_manager()
    
    # 使用 group_id = -1 标记为私信会话
    PRIVATE_MESSAGE_GROUP_ID = -1
    user_id_str = str(sender_qq)
    
    # 检查是否有待处理的人工查询
    if query_manager.has_pending_query_for_user(PRIVATE_MESSAGE_GROUP_ID, sender_qq):
        logger.info(f"[客户私信] 用户 {sender_qq} 有待处理的人工查询，仅更新上下文")
        await agent.update_context_only(
            group_id=PRIVATE_MESSAGE_GROUP_ID,
            user_id=user_id_str,
            content=text_content,
            images=images,
        )
        return
    
    # 调用智能体处理
    try:
        from ..agent import ResponseMode
        
        response = await agent.process_message(
            group_id=PRIVATE_MESSAGE_GROUP_ID,
            user_id=user_id_str,
            content=f"【私信咨询】{text_content}",
            images=images,
        )
        
        logger.info(f"[客户私信] LLM 返回: mode={response.mode}")
        
        clean_content = clean_response_for_qq(response.content)
        
        if response.mode == ResponseMode.DIRECT_REPLY:
            # 直接回复私信
            await bot.send_private_msg(user_id=sender_qq, message=clean_content)
            logger.info(f"[客户私信] 已回复客户 {sender_qq}")
            
        elif response.mode == ResponseMode.INTERNAL_COMMAND:
            # 需要人工查询
            hold_message = await agent.generate_hold_message(text_content)
            await bot.send_private_msg(user_id=sender_qq, message=clean_response_for_qq(hold_message))
            logger.info(f"[客户私信] 已发送稳住消息给 {sender_qq}")
            
            # 创建查询（使用 group_id = -1 标记为私信）
            session = agent.session_manager.get_session(PRIVATE_MESSAGE_GROUP_ID, user_id_str)
            recent_context = _build_query_context(session, text_content, f"客户{sender_qq}")
            
            await query_manager.create_query(
                group_id=PRIVATE_MESSAGE_GROUP_ID,  # 私信标记
                user_nickname=f"私信客户",
                user_qq=sender_qq,
                original_question=recent_context,
                query_request=response.content,
                customer_image_urls=image_urls,
            )
            
        elif response.mode == ResponseMode.BOUNDARY:
            await bot.send_private_msg(user_id=sender_qq, message=clean_content)
            logger.info(f"[客户私信] 已发送边界回复给 {sender_qq}")
            
    except Exception as e:
        logger.exception(f"[客户私信] 处理失败: {e}")
        await bot.send_private_msg(
            user_id=sender_qq, 
            message="抱歉，系统暂时出现问题，请稍后重试或在群里咨询。"
        )


# ==================== 驱动事件 ====================

driver = get_driver()


@driver.on_startup
async def on_startup():
    """启动时初始化"""
    global _summary_scheduler, _recovery_handler
    
    logger.info("Enterprise Support Agent initializing...")
    agent = get_agent()
    await agent.initialize()
    
    settings = get_settings()
    logger.info(f"客服 QQ 列表: {settings.staff_qq_list}")
    logger.info(f"人工查询 QQ 列表: {settings.manual_query_qq_list}")
    
    # 启动人工查询管理器
    query_manager = get_query_manager()
    query_manager.set_callbacks(
        send_private=send_private_message,
        send_group_at=send_group_at_message,
        send_private_image=send_private_image,  # 发送私信图片
    )
    
    # 设置审核超时自动通过的回调
    async def on_review_auto_approved(query):
        """审核超时自动通过时的回调"""
        from nonebot import get_bot
        try:
            bot = get_bot()
            await _reply_to_customer_with_images(
                bot=bot,
                group_id=query.group_id,
                user_qq=query.user_qq,
                text_content=query.prepared_response,
                image_urls=query.prepared_image_urls,
            )
            query.close()
            logger.info(f"[人工审核] 查询 [{query.id}] 超时自动通过，已发送给客户 {query.user_nickname}")
        except Exception as e:
            logger.exception(f"[人工审核] 超时回调失败: {e}")
    
    query_manager.set_review_approved_callback(on_review_auto_approved)
    query_manager.start()
    
    # 启动层级知识总结调度器
    try:
        from ...scheduler.knowledge_summary import KnowledgeSummaryScheduler
        
        _summary_scheduler = KnowledgeSummaryScheduler(
            settings=settings,
            session_manager=agent.session_manager,
            summary_base_dir=settings.project_root / "data" / "auto_summaries",
        )
        _summary_scheduler.start()
    except Exception as e:
        logger.warning(f"层级知识总结调度器启动失败: {e}")
    
    # 初始化启动恢复处理器（等待 Bot 连接后启动）
    try:
        from ..startup_recovery import StartupRecoveryHandler
        _recovery_handler = StartupRecoveryHandler(
            agent=agent,
            settings=settings,
            scan_days=2,
        )
        logger.info("[启动恢复] 处理器已创建，等待 Bot 连接...")
    except Exception as e:
        logger.warning(f"启动恢复处理器初始化失败: {e}")
    
    logger.info("Enterprise Support Agent initialized successfully")


@driver.on_shutdown
async def on_shutdown():
    """关闭时清理"""
    global _summary_scheduler, _pending_query_manager
    
    logger.info("Enterprise Support Agent shutting down...")
    
    # 停止人工查询管理器
    if _pending_query_manager:
        _pending_query_manager.stop()
    
    # 停止每日总结调度器
    if _summary_scheduler:
        _summary_scheduler.stop()
    
    for key in list(_user_buffers.keys()):
        await _process_buffer(key)
    
    agent = get_agent()
    await agent.shutdown()
    
    logger.info("Enterprise Support Agent shut down successfully")


@driver.on_bot_connect
async def on_bot_connect(bot: Bot):
    """Bot 连接成功后触发启动恢复"""
    global _recovery_handler, _bot_instance
    _bot_instance = bot
    
    logger.info(f"[Bot 连接] Bot {bot.self_id} 已连接")
    
    # 自动触发启动恢复
    if _recovery_handler and not _recovery_handler._has_completed:
        _recovery_handler.set_bot(bot)
        asyncio.create_task(_recovery_handler.run())  # 后台运行
        logger.info("[启动恢复] Bot 连接成功，已自动触发后台恢复任务")
