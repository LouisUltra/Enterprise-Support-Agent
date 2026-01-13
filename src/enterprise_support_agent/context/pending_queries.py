"""
待处理查询管理器

管理需要人工协助查询的任务，支持：
- 多客户并发查询的正确匹配
- 智能识别人工回复对应的客户
- 未匹配回复的追问机制
- 查询队列管理和超时处理
"""

import asyncio
import uuid
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, Callable, Awaitable

from nonebot.log import logger


class QueryStatus(str, Enum):
    """查询状态"""
    PENDING = "pending"           # 等待人工回复
    ANSWERED = "answered"         # 已收到回复
    AWAITING_REVIEW = "review"    # 等待人工审核回复内容
    CLOSED = "closed"             # 已关闭（已回复客户）
    CANCELLED = "cancelled"       # 已取消


class QueueState(str, Enum):
    """队列状态"""
    IDLE = "idle"                    # 空闲，可发送新查询
    WAITING_RESPONSE = "waiting"     # 等待人工回复
    WAITING_CLARIFY = "clarify"      # 等待澄清未匹配回复


@dataclass
class PendingQuery:
    """待处理的查询任务"""
    id: str                                    # 唯一标识
    group_id: int                              # 客户所在群
    user_nickname: str                         # 客户群昵称
    user_qq: str                               # 客户 QQ（用于 @ 回复）
    original_question: str                     # 客户原始问题
    query_request: str                         # 发送给人工的查询请求
    created_at: datetime = field(default_factory=datetime.now)
    last_reminder_at: datetime = field(default_factory=datetime.now)
    status: QueryStatus = QueryStatus.PENDING
    human_responses: list[str] = field(default_factory=list)
    human_image_urls: list[str] = field(default_factory=list)  # 人工发送的图片 URL
    customer_image_urls: list[str] = field(default_factory=list)  # 客户原始问题中的图片 URL
    reminder_count: int = 0                    # 催促次数
    
    # 审核相关字段
    prepared_response: str = ""                # 准备发给客户的回复
    prepared_image_urls: list[str] = field(default_factory=list)  # 准备发送的图片
    review_feedback: list[str] = field(default_factory=list)      # 审核意见历史
    review_timeout_task: Optional[asyncio.Task] = None            # 超时自动通过任务
    
    def add_response(self, response: str, image_urls: list[str] = None) -> None:
        """添加人工回复"""
        self.human_responses.append(response)
        if image_urls:
            self.human_image_urls.extend(image_urls)
        self.status = QueryStatus.ANSWERED
    
    def close(self) -> None:
        """关闭查询"""
        self.status = QueryStatus.CLOSED
    
    def needs_reminder(self, reminder_interval_minutes: int) -> bool:
        """检查是否需要催促"""
        if self.status != QueryStatus.PENDING:
            return False
        
        elapsed = (datetime.now() - self.last_reminder_at).total_seconds()
        return elapsed >= reminder_interval_minutes * 60
    
    def mark_reminded(self) -> None:
        """标记已催促"""
        self.last_reminder_at = datetime.now()
        self.reminder_count += 1


@dataclass
class UnmatchedResponse:
    """未匹配的人工回复暂存"""
    human_qq: int
    response: str
    image_urls: list[str]
    received_at: datetime = field(default_factory=datetime.now)
    asked_for_clarification: bool = False


# 回调类型定义
SendPrivateMessageCallback = Callable[[int, str], Awaitable[None]]
SendGroupMessageCallback = Callable[[int, str, str], Awaitable[None]]
SendPrivateImageCallback = Callable[[int, str], Awaitable[None]]  # 发送私信图片(qq, image_url)


class PendingQueryManager:
    """
    待处理查询管理器
    
    新功能：
    - 智能匹配：根据人工回复中的客户名称/QQ 自动匹配
    - 追问机制：无法匹配时追问人工
    - 队列管理：追问期间暂停新查询，超时后处理队列
    """
    
    # 配置
    CLARIFY_TIMEOUT_SECONDS = 60  # 有新查询排队时的澄清超时
    
    def __init__(
        self,
        reminder_interval_minutes: int = 30,
        manual_query_qq_list: list[int] = None,
    ):
        self.reminder_interval_minutes = reminder_interval_minutes
        self.manual_query_qq_list = manual_query_qq_list or []
        
        # 活跃查询 {query_id: PendingQuery}
        self._queries: dict[str, PendingQuery] = {}
        
        # 队列状态管理
        self._queue_state = QueueState.IDLE
        self._pending_queue: list[PendingQuery] = []  # 等待发送的查询
        
        # 未匹配回复暂存
        self._unmatched_responses: list[UnmatchedResponse] = []
        self._deferred_unmatched: list[UnmatchedResponse] = []  # 超时后暂存的
        self._clarify_started_at: Optional[datetime] = None
        
        # 催促任务
        self._reminder_task: Optional[asyncio.Task] = None
        self._queue_process_task: Optional[asyncio.Task] = None
        
        # 回调函数
        self._send_private_message: Optional[SendPrivateMessageCallback] = None
        self._send_group_at_message: Optional[SendGroupMessageCallback] = None
        self._send_private_image: Optional[SendPrivateImageCallback] = None  # 发送私信图片
        self._on_review_approved: Optional[Callable[[PendingQuery], Awaitable[None]]] = None
    
    @property
    def _send_private(self) -> Optional[SendPrivateMessageCallback]:
        """发送私信回调的别名"""
        return self._send_private_message
    
    def set_callbacks(
        self,
        send_private: SendPrivateMessageCallback,
        send_group_at: SendGroupMessageCallback,
        send_private_image: SendPrivateImageCallback = None,  # 发送私信图片
    ) -> None:
        """设置消息发送回调"""
        self._send_private_message = send_private
        self._send_group_at_message = send_group_at
        self._send_private_image = send_private_image
    
    def is_waiting_clarification(self) -> bool:
        """是否正在等待澄清"""
        return self._queue_state == QueueState.WAITING_CLARIFY
    
    def reset_state(self) -> None:
        """
        重置队列状态（用于手动恢复卡住的状态）
        
        注意：这会清空未匹配的回复，但不会影响正在处理的查询
        """
        self._queue_state = QueueState.IDLE
        self._unmatched_responses.clear()
        self._deferred_unmatched.clear()
        logger.info("[人工查询] 队列状态已重置为 IDLE")
        
        # 尝试处理队列中的下一个查询
        asyncio.create_task(self._process_next_in_queue())
    
    def get_pending_queries_list(self) -> list[PendingQuery]:
        """获取所有待处理的查询列表（用于追问时展示）"""
        return [q for q in self._queries.values() if q.status == QueryStatus.PENDING]
    
    def has_pending_query_for_user(self, group_id: int, user_qq: str) -> bool:
        """
        检查指定用户是否有待处理的查询
        
        Args:
            group_id: 群号
            user_qq: 用户 QQ 号（字符串或整数均可）
            
        Returns:
            如果用户有 PENDING 或 ANSWERED（待确认）状态的查询，返回 True
        """
        user_qq_str = str(user_qq)
        for query in self._queries.values():
            if (query.group_id == group_id 
                and str(query.user_qq) == user_qq_str
                and query.status in (QueryStatus.PENDING, QueryStatus.ANSWERED, QueryStatus.AWAITING_REVIEW)):
                return True
        return False
    
    async def create_query(
        self,
        group_id: int,
        user_nickname: str,
        user_qq: str,
        original_question: str,
        query_request: str,
        customer_image_urls: list[str] = None,  # 客户原始图片
    ) -> PendingQuery:
        """
        创建新的待处理查询
        """
        query_id = str(uuid.uuid4())[:8]
        
        query = PendingQuery(
            id=query_id,
            group_id=group_id,
            user_nickname=user_nickname,
            user_qq=user_qq,
            original_question=original_question,
            query_request=query_request,
            customer_image_urls=customer_image_urls or [],
        )
        
        self._queries[query_id] = query
        
        # 根据队列状态决定是否立即发送
        if self._queue_state == QueueState.IDLE:
            await self._send_query_to_humans(query)
            self._queue_state = QueueState.WAITING_RESPONSE
        else:
            # 追问或等待中，加入队列
            self._pending_queue.append(query)
            logger.info(f"[人工查询] 查询 {query_id} 加入队列，当前队列长度: {len(self._pending_queue)}")
        
        logger.info(f"[人工查询] 创建查询 {query_id}: {query_request[:50]}...")
        
        return query
    
    async def _send_query_to_humans(self, query: PendingQuery) -> None:
        """向人工 QQ 发送查询请求（包含客户原始图片）"""
        if not self._send_private_message:
            logger.warning("[人工查询] 私信回调未设置")
            return
        
        # 构建消息格式
        img_count = len(query.customer_image_urls)
        img_hint = f"\n📷 客户附带 {img_count} 张图片（见下）" if img_count > 0 else ""
        
        # 原始问题现在包含完整的对话上下文，需要展示更多
        question_text = query.original_question
        if len(question_text) > 800:
            question_text = question_text[:800] + "..."
        
        message = (
            f"📋 查询请求 [{query.id}]\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👤 客户：{query.user_nickname} (QQ: {query.user_qq})\n"
            f"📍 来自群：{query.group_id}{img_hint}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"❓ 对话背景：\n{question_text}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🔍 智能体分析（仅供参考）：\n{query.query_request}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ 请根据对话背景处理，智能体的 SQL 可能有误\n"
            f"   回复时请注明：{query.user_nickname} 或 {query.user_qq}"
        )
        
        for qq in self.manual_query_qq_list:
            try:
                # 发送文本消息
                await self._send_private_message(qq, message)
                
                # 发送客户原始图片
                if query.customer_image_urls and self._send_private_image:
                    for img_url in query.customer_image_urls[:6]:  # 最多 6 张
                        await self._send_private_image(qq, img_url)
                        
                logger.info(f"[人工查询] 已发送给 {qq}（包含 {img_count} 张图片）")
            except Exception as e:
                logger.warning(f"[人工查询] 发送给 {qq} 失败: {e}")
    
    def _match_response_to_query(self, response: str) -> Optional[PendingQuery]:
        """
        智能匹配：根据回复内容中的客户标识匹配到对应查询
        
        匹配规则：
        1. 精确匹配 QQ 号
        2. 精确匹配客户昵称
        3. 模糊匹配（客户昵称的一部分）
        """
        pending = self.get_pending_queries_list()
        if not pending:
            return None
        
        # 如果只有一个待处理查询，直接匹配
        if len(pending) == 1:
            logger.info(f"[人工查询] 只有一个待处理查询，直接匹配到 {pending[0].user_nickname}")
            return pending[0]
        
        response_lower = response.lower()
        
        # 1. 精确匹配 QQ 号
        for query in pending:
            if query.user_qq in response:
                logger.info(f"[人工查询] 通过 QQ 号精确匹配到 {query.user_nickname}")
                return query
        
        # 2. 精确匹配客户昵称
        for query in pending:
            if query.user_nickname in response:
                logger.info(f"[人工查询] 通过昵称精确匹配到 {query.user_nickname}")
                return query
        
        # 3. 模糊匹配（昵称的前几个字或关键词）
        for query in pending:
            # 提取昵称中的关键词（中文2个字以上，英文3个字符以上）
            nickname = query.user_nickname
            # 尝试匹配昵称的前缀
            if len(nickname) >= 2:
                for i in range(2, len(nickname) + 1):
                    prefix = nickname[:i]
                    if prefix in response:
                        logger.info(f"[人工查询] 通过昵称前缀 '{prefix}' 模糊匹配到 {query.user_nickname}")
                        return query
        
        return None
    
    async def handle_human_response(
        self,
        human_qq: int,
        response: str,
        image_urls: list[str] = None,
    ) -> Optional[PendingQuery]:
        """
        处理人工回复
        
        Returns:
            匹配到的查询对象，如果需要澄清返回 None
        """
        image_urls = image_urls or []
        
        # 尝试智能匹配
        matched_query = self._match_response_to_query(response)
        
        if matched_query:
            # 匹配成功
            matched_query.add_response(response, image_urls)
            logger.info(f"[人工查询] 匹配成功: {matched_query.user_nickname} (QQ: {matched_query.user_qq})")
            
            # 恢复队列状态
            self._queue_state = QueueState.IDLE
            # 异步处理队列中的下一个
            asyncio.create_task(self._process_next_in_queue())
            
            return matched_query
        
        # 无法匹配，暂存并追问
        unmatched = UnmatchedResponse(
            human_qq=human_qq,
            response=response,
            image_urls=image_urls,
        )
        self._unmatched_responses.append(unmatched)
        
        # 切换到等待澄清状态
        self._queue_state = QueueState.WAITING_CLARIFY
        self._clarify_started_at = datetime.now()
        
        # 追问
        await self._ask_for_clarification(human_qq, response)
        
        # 启动超时检查
        asyncio.create_task(self._check_clarify_timeout())
        
        return None
    
    async def handle_clarification_response(
        self,
        human_qq: int,
        response: str,
    ) -> Optional[PendingQuery]:
        """处理澄清回复"""
        if not self._unmatched_responses:
            return None
        
        # 尝试根据澄清内容匹配
        matched_query = self._match_response_to_query(response)
        
        if matched_query:
            # 将之前暂存的回复追加到匹配的查询
            unmatched = self._unmatched_responses.pop(0)
            matched_query.add_response(unmatched.response, unmatched.image_urls)
            
            logger.info(f"[人工查询] 澄清成功: 之前的回复匹配到 {matched_query.user_nickname}")
            
            # 恢复队列状态
            self._queue_state = QueueState.IDLE
            asyncio.create_task(self._process_next_in_queue())
            
            return matched_query
        
        # 还是无法匹配，继续追问
        await self._ask_for_clarification(human_qq, "")
        return None
    
    async def _ask_for_clarification(self, human_qq: int, response: str) -> None:
        """追问人工：这条回复是给哪位客户的"""
        if not self._send_private_message:
            return
        
        pending = self.get_pending_queries_list()
        
        # 构建客户列表
        customer_list = ""
        for i, q in enumerate(pending, 1):
            customer_list += f"{i}️⃣ {q.user_nickname} (QQ: {q.user_qq})\n"
        
        preview = response[:50] + "..." if len(response) > 50 else response
        
        message = (
            f"❓ 无法识别这条回复是给哪位客户的\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"收到的回复：{preview}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"当前等待中的客户：\n"
            f"{customer_list}"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"请回复客户名称或QQ号"
        )
        
        try:
            await self._send_private_message(human_qq, message)
            logger.info(f"[人工查询] 已向 {human_qq} 追问客户身份")
        except Exception as e:
            logger.warning(f"[人工查询] 追问失败: {e}")
    
    async def _check_clarify_timeout(self) -> None:
        """检查澄清超时"""
        await asyncio.sleep(self.CLARIFY_TIMEOUT_SECONDS)
        
        # 检查是否仍在等待澄清且有队列排队
        if self._queue_state == QueueState.WAITING_CLARIFY and self._pending_queue:
            logger.info("[人工查询] 澄清超时，有新查询排队，暂存未匹配回复")
            
            # 将未匹配的回复移到 deferred
            if self._unmatched_responses:
                self._deferred_unmatched.extend(self._unmatched_responses)
                self._unmatched_responses.clear()
            
            # 恢复队列状态，处理下一个
            self._queue_state = QueueState.IDLE
            await self._process_next_in_queue()
    
    async def _process_next_in_queue(self) -> None:
        """处理队列中的下一个查询"""
        # 先检查是否有延迟的未匹配回复需要追问
        if self._deferred_unmatched and self._queue_state == QueueState.IDLE:
            # 处理完当前查询后，回过头来问之前未匹配的
            deferred = self._deferred_unmatched.pop(0)
            for qq in self.manual_query_qq_list:
                message = (
                    f"📌 之前有一条回复未能识别客户\n"
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"回复内容：{deferred.response[:80]}...\n"
                    f"━━━━━━━━━━━━━━━━━━\n"
                    f"请问这条回复是给哪位客户的？\n"
                    f"如不需要请回复「跳过」"
                )
                try:
                    await self._send_private_message(qq, message)
                except Exception:
                    pass
        
        # 发送队列中的下一个查询
        if self._pending_queue and self._queue_state == QueueState.IDLE:
            next_query = self._pending_queue.pop(0)
            await self._send_query_to_humans(next_query)
            self._queue_state = QueueState.WAITING_RESPONSE
            logger.info(f"[人工查询] 从队列发送下一个查询: {next_query.id}")
    
    async def send_followup_to_humans(
        self,
        query: PendingQuery,
        followup_message: str,
    ) -> None:
        """向人工发送追问"""
        if not self._send_private_message:
            return
        
        message = (
            f"🔄 追问 [{query.id}]\n"
            f"👤 客户：{query.user_nickname} (QQ: {query.user_qq})\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"{followup_message}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"💡 请继续回复（注明客户名称或QQ）"
        )
        
        # 重置状态为待处理
        query.status = QueryStatus.PENDING
        
        for qq in self.manual_query_qq_list:
            try:
                await self._send_private_message(qq, message)
            except Exception as e:
                logger.warning(f"[人工查询] 追问发送失败: {e}")
    
    async def _send_reminder(self, query: PendingQuery) -> None:
        """发送催促消息"""
        if not self._send_private_message:
            return
        
        message = (
            f"⏰ 提醒 [{query.id}]\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"客户 {query.user_nickname} (QQ: {query.user_qq}) 还在等待查询结果\n"
            f"问题：{query.original_question[:50]}...\n"
            f"已等待 {query.reminder_count * self.reminder_interval_minutes} 分钟\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"💡 请尽快回复查询结果（注明客户名称或QQ）"
        )
        
        for qq in self.manual_query_qq_list:
            try:
                await self._send_private_message(qq, message)
            except Exception as e:
                logger.warning(f"[人工查询] 催促发送失败: {e}")
        
        query.mark_reminded()
        logger.info(f"[人工查询] 已催促查询 {query.id}，第 {query.reminder_count} 次")
    
    async def _reminder_loop(self) -> None:
        """催促循环"""
        while True:
            try:
                await asyncio.sleep(60)  # 每分钟检查一次
                
                for query in list(self._queries.values()):
                    if query.needs_reminder(self.reminder_interval_minutes):
                        await self._send_reminder(query)
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.exception(f"[人工查询] 催促循环异常: {e}")
    
    def start(self) -> None:
        """启动管理器"""
        if self._reminder_task is None:
            self._reminder_task = asyncio.create_task(self._reminder_loop())
            logger.info(f"[人工查询] 管理器已启动，催促间隔 {self.reminder_interval_minutes} 分钟")
    
    def stop(self) -> None:
        """停止管理器"""
        if self._reminder_task:
            self._reminder_task.cancel()
            self._reminder_task = None
            logger.info("[人工查询] 管理器已停止")
    
    def get_pending_queries(self) -> list[PendingQuery]:
        """获取所有待处理查询"""
        return [q for q in self._queries.values() if q.status == QueryStatus.PENDING]
    
    def get_query(self, query_id: str) -> Optional[PendingQuery]:
        """根据 ID 获取查询"""
        return self._queries.get(query_id)
    
    # ==================== 审核流程相关方法 ====================
    
    def get_awaiting_review_query(self, human_qq: int = None) -> Optional[PendingQuery]:
        """
        获取当前等待审核的查询
        
        Args:
            human_qq: 可选，如果指定则只返回该人工 QQ 相关的查询
            
        Returns:
            等待审核的查询，如果没有则返回 None
        """
        for query in self._queries.values():
            if query.status == QueryStatus.AWAITING_REVIEW:
                return query
        return None
    
    async def submit_for_review(
        self,
        query: PendingQuery,
        prepared_response: str,
        prepared_image_urls: list[str] = None,
    ) -> None:
        """
        提交回复草稿给人工审核
        
        Args:
            query: 查询对象
            prepared_response: 准备发给客户的回复
            prepared_image_urls: 准备发送的图片 URL 列表
        """
        query.prepared_response = prepared_response
        query.prepared_image_urls = prepared_image_urls or []
        query.status = QueryStatus.AWAITING_REVIEW
        
        # 发送审核请求
        await self._send_review_request(query)
        
        # 启动 5 分钟超时任务
        if query.review_timeout_task:
            query.review_timeout_task.cancel()
        query.review_timeout_task = asyncio.create_task(
            self._review_timeout(query)
        )
        
        logger.info(f"[人工审核] 查询 [{query.id}] 已提交审核")
    
    async def _send_review_request(self, query: PendingQuery) -> None:
        """发送审核请求给人工"""
        review_msg = (
            f"📝 回复审核 [{query.id}]\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👤 客户：{query.user_nickname} (QQ: {query.user_qq})\n"
            f"❓ 原问题：{query.original_question[:100]}{'...' if len(query.original_question) > 100 else ''}\n"
            f"\n"
            f"📋 准备回复：\n"
            f"{query.prepared_response}\n"
            f"\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"✅ 输入 yes/是 确认发送\n"
            f"✏️ 或直接回复修改意见\n"
            f"⏰ 5分钟无回复将自动发送"
        )
        
        # 发送给所有人工查询 QQ
        for qq in self.manual_query_qq_list:
            if self._send_private:
                await self._send_private(qq, review_msg)
    
    async def _review_timeout(self, query: PendingQuery) -> None:
        """5分钟超时自动通过"""
        try:
            await asyncio.sleep(5 * 60)  # 5 分钟
            
            if query.status == QueryStatus.AWAITING_REVIEW:
                logger.info(f"[人工审核] 查询 [{query.id}] 超时自动通过")
                # 标记为需要发送（由外部调用者处理）
                query.status = QueryStatus.ANSWERED  # 临时设为 ANSWERED，触发发送
                
                # 通知人工
                for qq in self.manual_query_qq_list:
                    if self._send_private:
                        await self._send_private(
                            qq, 
                            f"⏰ 查询 [{query.id}] 审核超时，已自动通过并发送给客户"
                        )
                
                # 触发回调发送给客户
                if self._on_review_approved:
                    await self._on_review_approved(query)
                    
        except asyncio.CancelledError:
            pass  # 任务被取消（人工已回复）
    
    async def handle_review_response(
        self,
        human_qq: int,
        response: str,
    ) -> tuple[Optional[PendingQuery], bool, str]:
        """
        处理审核响应
        
        Args:
            human_qq: 人工 QQ
            response: 人工回复内容
            
        Returns:
            (query, is_approved, content)
            - 如果通过: (query, True, prepared_response)
            - 如果需修改: (query, False, 修改意见)
            - 无匹配: (None, False, "")
        """
        query = self.get_awaiting_review_query()
        if not query:
            return None, False, ""
        
        # 取消超时任务
        if query.review_timeout_task:
            query.review_timeout_task.cancel()
            query.review_timeout_task = None
        
        # 检查是否是审核批准
        approve_keywords = ["yes", "y", "是", "好", "ok", "通过", "可以", "行"]
        if response.strip().lower() in approve_keywords:
            # 审核通过
            logger.info(f"[人工审核] 查询 [{query.id}] 审核通过")
            prepared = query.prepared_response
            prepared_images = query.prepared_image_urls
            
            # 状态改为 ANSWERED（等待发送）
            query.status = QueryStatus.ANSWERED
            
            return query, True, prepared
        else:
            # 收到修改意见
            query.review_feedback.append(response)
            logger.info(f"[人工审核] 查询 [{query.id}] 收到修改意见: {response[:50]}...")
            
            return query, False, response
    
    def set_review_approved_callback(
        self, 
        callback: Callable[[PendingQuery], Awaitable[None]]
    ) -> None:
        """设置审核通过（超时自动通过）的回调"""
        self._on_review_approved = callback

