"""
Message Buffer Tests
"""

import pytest
import asyncio
from enterprise_support_agent.bot.message_buffer import MessageBuffer
from enterprise_support_agent.llm.base import ImageData


class TestMessageBuffer:
    """Message buffer tests"""
    
    @pytest.fixture
    def received_messages(self):
        """Store received messages"""
        return []
    
    @pytest.fixture
    def buffer(self, received_messages):
        """Create test buffer"""
        async def handler(group_id, user_id, content, images):
            received_messages.append({
                "group_id": group_id,
                "user_id": user_id,
                "content": content,
                "images": images,
            })
        
        return MessageBuffer(
            buffer_seconds=1,  # 1 second for testing
            on_message_ready=handler,
        )
    
    @pytest.mark.asyncio
    async def test_single_message(self, buffer, received_messages):
        """Test single message"""
        await buffer.add_message(666666, "user1", "Hello")
        
        # Wait for buffer time
        await asyncio.sleep(1.5)
        
        assert len(received_messages) == 1
        assert received_messages[0]["content"] == "Hello"
    
    @pytest.mark.asyncio
    async def test_multiple_messages_merged(self, buffer, received_messages):
        """Test multiple messages merged"""
        await buffer.add_message(666666, "user1", "This is first")
        await asyncio.sleep(0.3)
        await buffer.add_message(666666, "user1", "This is second")
        await asyncio.sleep(0.3)
        await buffer.add_message(666666, "user1", "This is third")
        
        # Wait for buffer time
        await asyncio.sleep(1.5)
        
        assert len(received_messages) == 1
        assert "first" in received_messages[0]["content"]
        assert "second" in received_messages[0]["content"]
        assert "third" in received_messages[0]["content"]
    
    @pytest.mark.asyncio
    async def test_different_users_separate(self, buffer, received_messages):
        """Test different users processed separately"""
        await buffer.add_message(666666, "user1", "User 1 message")
        await buffer.add_message(666666, "user2", "User 2 message")
        
        # Wait for buffer time
        await asyncio.sleep(1.5)
        
        assert len(received_messages) == 2
    
    @pytest.mark.asyncio
    async def test_cancel_buffer(self, buffer, received_messages):
        """Test canceling buffer"""
        await buffer.add_message(666666, "user1", "Message to be cancelled")
        
        # Cancel
        buffer.cancel_user_buffer(666666, "user1")
        
        # Wait for buffer time
        await asyncio.sleep(1.5)
        
        # Should not receive message
        assert len(received_messages) == 0
    
    @pytest.mark.asyncio
    async def test_flush_all(self, buffer, received_messages):
        """Test flushing all messages immediately"""
        await buffer.add_message(666666, "user1", "Message 1")
        await buffer.add_message(666666, "user2", "Message 2")
        
        # Flush immediately
        await buffer.flush_all()
        
        assert len(received_messages) == 2
