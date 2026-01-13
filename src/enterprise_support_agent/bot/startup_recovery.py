"""
启动恢复处理器

每次启动时扫描最近群消息历史，识别并处理未解决的客户问题
"""

import asyncio
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Optional

from nonebot.log import logger


@dataclass
class UnresolvedIssue:
    """未解决的客户问题"""
    group_id: int
    user_qq: str
    user_nickname: str
    question: str
    timestamp: datetime
    context: list[str] = field(default_factory=list)  # 上下文消息
    image_urls: list[str] = field(default_factory=list)  # 图片 URL 列表


class StartupRecoveryHandler:
    """
    启动恢复处理器
    
    功能：
    - 扫描最近 N 天的群消息历史
    - 使用 LLM 识别未解决的问题
    - 后台处理遗留问题，不阻塞新消息
    """
    
    def __init__(
        self,
        agent,  # CustomerServiceAgent
        settings,
        scan_days: int = 7,  # 扫描 7 天，覆盖一周的历史消息
    ):
        self.agent = agent
        self.settings = settings
        self.scan_days = scan_days
        self._bot = None
        self._is_running = False
        self._has_completed = False  # 新增：确保只执行一次
        self._recovery_queue: list[UnresolvedIssue] = []
    
    def set_bot(self, bot) -> None:
        """设置 Bot 实例"""
        self._bot = bot
    
    async def run(self) -> None:
        """
        执行启动恢复（后台运行，只执行一次）
        """
        # 【关键修复】已完成过就不再执行
        if self._has_completed:
            return
        
        if self._is_running:
            logger.warning("[启动恢复] 已在运行中")
            return
        
        self._is_running = True
        logger.info(f"[启动恢复] 开始扫描最近 {self.scan_days} 天的群消息...")
        
        try:
            # 1. 扫描各群的历史消息
            for group_id in self.settings.qq_groups:
                await self._scan_group_history(group_id)
            
            logger.info(f"[启动恢复] 发现 {len(self._recovery_queue)} 个未解决问题")
            
            # 2. 逐个处理未解决问题
            await self._process_recovery_queue()
            
        except Exception as e:
            logger.exception(f"[启动恢复] 执行失败: {e}")
        finally:
            self._is_running = False
            self._has_completed = True  # 标记已完成，不再执行
            logger.info("[启动恢复] 完成（本次启动不再重复执行）")
    
    async def _scan_group_history(self, group_id: int) -> None:
        """扫描单个群的历史消息"""
        if not self._bot:
            logger.warning("[启动恢复] Bot 未设置，跳过扫描")
            return
        
        try:
            # 获取群消息历史（OneBot API）
            # 注意：不同协议端对此 API 的支持程度不同
            messages = await self._bot.get_group_msg_history(
                group_id=group_id,
                count=100,  # 获取最近 100 条
            )
            
            if not messages or "messages" not in messages:
                logger.info(f"[启动恢复] 群 {group_id} 无历史消息")
                return
            
            msg_list = messages.get("messages", [])
            logger.info(f"[启动恢复] 群 {group_id} 获取到 {len(msg_list)} 条消息")
            
            # 过滤最近 N 天的消息
            cutoff_time = datetime.now() - timedelta(days=self.scan_days)
            recent_messages = []
            
            for msg in msg_list:
                msg_time = datetime.fromtimestamp(msg.get("time", 0))
                if msg_time >= cutoff_time:
                    recent_messages.append(msg)
            
            # 分析消息流，找出未解决问题
            await self._analyze_messages(group_id, recent_messages)
            
        except Exception as e:
            logger.warning(f"[启动恢复] 群 {group_id} 扫描失败: {e}")
    
    async def _analyze_messages(self, group_id: int, messages: list) -> None:
        """
        分析消息流，识别未解决的问题
        
        识别规则：
        1. 普通用户的提问后没有客服/智能体回复
        2. 客户表示"不对"/"还是不行"/"没解决"的问题
        3. 客服回复时会 @ 用户（通过 QQ 号识别）
        """
        if not messages:
            return
        
        # 按时间排序
        messages = sorted(messages, key=lambda x: x.get("time", 0))
        
        # 获取客服 QQ 列表
        staff_qq_set = set(str(qq) for qq in self.settings.staff_qq_list)
        bot_qq = str(self._bot.self_id) if self._bot else ""
        
        # 遍历消息，构建用户消息和回复关系
        user_last_question: dict[str, dict] = {}  # user_id -> {msg, replied}
        
        for msg in messages:
            sender_id = str(msg.get("sender", {}).get("user_id", ""))
            sender_nickname = (
                msg.get("sender", {}).get("card") or 
                msg.get("sender", {}).get("nickname") or 
                sender_id
            )
            
            # 提取消息内容、@ 信息和图片
            raw_message = msg.get("raw_message", "") or msg.get("message", "")
            at_qq_list = []  # 提取消息中 @ 的 QQ 号
            image_urls = []  # 提取图片 URL
            
            if isinstance(raw_message, list):
                # 如果是消息段列表，提取文本、@ 信息和图片
                text_parts = []
                for seg in raw_message:
                    if isinstance(seg, dict):
                        if seg.get("type") == "text":
                            text_parts.append(seg.get("data", {}).get("text", ""))
                        elif seg.get("type") == "at":
                            # 提取 @ 的 QQ 号
                            at_qq = seg.get("data", {}).get("qq", "")
                            if at_qq:
                                at_qq_list.append(str(at_qq))
                        elif seg.get("type") == "image":
                            # 提取图片 URL
                            img_url = seg.get("data", {}).get("url", "")
                            if img_url:
                                image_urls.append(img_url)
                raw_message = " ".join(text_parts)
            else:
                # 从 CQ 码中提取 @ 信息：[CQ:at,qq=123456]
                import re
                at_matches = re.findall(r'\[CQ:at,qq=(\d+)\]', str(raw_message))
                at_qq_list.extend(at_matches)
                # 从 CQ 码中提取图片信息：[CQ:image,url=...]
                img_matches = re.findall(r'\[CQ:image[^\]]*url=([^\],]+)', str(raw_message))
                image_urls.extend(img_matches)
            
            text = str(raw_message).strip()
            has_image = len(image_urls) > 0
            
            # 对于纯图片消息，标记为 [附带图片]
            if not text and has_image:
                text = "[附带图片]"
            
            if not text and not at_qq_list and not has_image:
                continue
            
            # 客服或机器人的消息：标记被 @ 到的用户为已回复
            if sender_id in staff_qq_set or sender_id == bot_qq:
                for at_qq in at_qq_list:
                    # 通过 QQ 号精确匹配
                    if at_qq in user_last_question:
                        user_last_question[at_qq]["replied"] = True
                        logger.debug(f"[启动恢复] 用户 {at_qq} 被 @ 回复，标记为已解决")
                continue
            
            # 普通用户消息
            # 检查是否是表达不满/未解决的消息
            unsatisfied_indicators = [
                "不对", "不行", "没解决", "还是", "不是这个", 
                "没用", "不管用", "?", "？", "怎么办"
            ]
            
            is_question = any(ind in text for ind in ["?", "？", "怎么", "如何", "请问", "帮我"])
            is_unsatisfied = any(ind in text for ind in unsatisfied_indicators)
            
            # 含图片的消息也视为可能需要处理的问题
            if is_question or is_unsatisfied or has_image:
                user_last_question[sender_id] = {
                    "msg": msg,
                    "text": text,
                    "nickname": sender_nickname,
                    "time": datetime.fromtimestamp(msg.get("time", 0)),
                    "replied": False,
                    "image_urls": image_urls,  # 保存图片 URL
                }
        
        # 找出未回复的问题
        for sender_id, info in user_last_question.items():
            if not info["replied"]:
                issue = UnresolvedIssue(
                    group_id=group_id,
                    user_qq=sender_id,
                    user_nickname=info["nickname"],
                    question=info["text"][:200],
                    timestamp=info["time"],
                    image_urls=info.get("image_urls", []),  # 传递图片 URL
                )
                self._recovery_queue.append(issue)
                img_count = len(info.get("image_urls", []))
                logger.info(f"[启动恢复] 发现未解决问题: {info['nickname']}: {info['text'][:50]}... (图片: {img_count}张)")
    
    async def _process_recovery_queue(self) -> None:
        """处理恢复队列中的问题"""
        from nonebot.adapters.onebot.v11 import MessageSegment
        from enterprise_support_agent.bot.agent import ResponseMode
        from enterprise_support_agent.llm.base import ImageData
        import httpx
        
        for issue in self._recovery_queue:
            try:
                # 检查是否超过 7 天（与 scan_days 一致）
                if datetime.now() - issue.timestamp > timedelta(days=7):
                    logger.info(f"[启动恢复] 跳过过期问题: {issue.user_nickname}")
                    continue
                
                logger.info(f"[启动恢复] 处理: {issue.user_nickname} 的问题 (图片: {len(issue.image_urls)}张)")
                
                # 下载图片（如果有）
                images: list[ImageData] = []
                if issue.image_urls:
                    async with httpx.AsyncClient(timeout=15) as client:
                        for img_url in issue.image_urls[:6]:  # 最多处理 6 张图片
                            try:
                                resp = await client.get(img_url)
                                if resp.status_code == 200:
                                    content_type = resp.headers.get("content-type", "image/png")
                                    images.append(ImageData(data=resp.content, mime_type=content_type))
                                    logger.debug(f"[启动恢复] 图片下载成功: {len(resp.content)} bytes")
                            except Exception as e:
                                logger.warning(f"[启动恢复] 图片下载失败: {e}")
                
                # 构建问题内容（包含图片提示）
                question_content = f"【历史遗留问题】{issue.question}"
                if images:
                    question_content += f"\n（客户发送了 {len(images)} 张图片）"
                
                # 调用智能体处理（使用 QQ 号作为 user_id，与正常消息流一致）
                response = await self.agent.process_message(
                    group_id=issue.group_id,
                    user_id=str(issue.user_qq),  # 使用 QQ 号
                    content=question_content,
                    images=images if images else None,  # 传递图片
                )
                
                # 【关键修复】检查响应模式，只有直接回复才发送到群
                if response.mode == ResponseMode.INTERNAL_COMMAND:
                    # 内部指令模式：不在启动恢复中处理，跳过
                    # 这类问题需要人工介入，不适合自动恢复
                    logger.info(f"[启动恢复] 跳过内部指令模式: {issue.user_nickname} (需人工介入)")
                    continue
                
                if response.mode == ResponseMode.BOUNDARY:
                    # 边界问题：也跳过，不适合恢复处理
                    logger.info(f"[启动恢复] 跳过边界问题: {issue.user_nickname}")
                    continue
                
                # 只处理直接回复模式
                if self._bot and response.content and response.mode == ResponseMode.DIRECT_REPLY:
                    from enterprise_support_agent.utils.text_formatter import clean_response_for_qq
                    
                    # 添加说明这是恢复处理
                    prefix = "【抱歉久等了】"
                    reply_text = prefix + clean_response_for_qq(response.content)
                    
                    reply = MessageSegment.at(issue.user_qq) + " " + reply_text
                    await self._bot.send_group_msg(group_id=issue.group_id, message=reply)
                    
                    logger.info(f"[启动恢复] 已回复 {issue.user_nickname}")
                
                # 间隔一下，避免刷屏
                await asyncio.sleep(3)
                
            except Exception as e:
                logger.warning(f"[启动恢复] 处理失败: {e}")
    
    def get_queue_size(self) -> int:
        """获取待处理队列大小"""
        return len(self._recovery_queue)
