"""
User Session Management Tests
"""

import pytest
import asyncio
from enterprise_support_agent.context.session import UserSession, SessionManager
from enterprise_support_agent.llm.base import MessageRole


class TestUserSession:
    """User session tests"""
    
    def test_create_session(self):
        """Test session creation"""
        session = UserSession(user_id="12345", group_id=666666)
        assert session.user_id == "12345"
        assert session.group_id == 666666
        assert len(session.messages) == 0
    
    def test_add_messages(self):
        """Test adding messages"""
        session = UserSession(user_id="12345", group_id=666666)
        
        session.add_user_message("Hello")
        assert len(session.messages) == 1
        assert session.messages[0].role == MessageRole.USER
        assert session.messages[0].content == "Hello"
        
        session.add_assistant_message("Hi, how can I help you?")
        assert len(session.messages) == 2
        assert session.messages[1].role == MessageRole.ASSISTANT
    
    def test_get_context_messages(self):
        """Test getting context messages"""
        session = UserSession(user_id="12345", group_id=666666)
        
        # Add 25 messages
        for i in range(25):
            session.add_user_message(f"Message {i}")
        
        # Should return most recent 20 by default
        context = session.get_context_messages()
        assert len(context) == 20
        assert context[0].content == "Message 5"
        assert context[-1].content == "Message 24"
    
    def test_clear_history(self):
        """Test clearing history"""
        session = UserSession(user_id="12345", group_id=666666)
        session.add_user_message("Test message")
        
        session.clear_history()
        assert len(session.messages) == 0


class TestSessionManager:
    """Session manager tests"""
    
    def test_get_session(self):
        """Test getting session"""
        manager = SessionManager(timeout_minutes=30)
        
        session = manager.get_session(666666, "12345")
        assert session.user_id == "12345"
        assert session.group_id == 666666
        
        # Getting again should return same session
        session2 = manager.get_session(666666, "12345")
        assert session is session2
    
    def test_different_users_different_sessions(self):
        """Test different users have different sessions"""
        manager = SessionManager()
        
        session1 = manager.get_session(666666, "user1")
        session2 = manager.get_session(666666, "user2")
        
        assert session1 is not session2
        assert session1.user_id == "user1"
        assert session2.user_id == "user2"
    
    def test_same_user_different_groups(self):
        """Test same user in different groups has different sessions"""
        manager = SessionManager()
        
        session1 = manager.get_session(111111, "user1")
        session2 = manager.get_session(222222, "user1")
        
        assert session1 is not session2
        assert session1.group_id == 111111
        assert session2.group_id == 222222
    
    def test_remove_session(self):
        """Test removing session"""
        manager = SessionManager()
        
        manager.get_session(666666, "12345")
        assert manager.get_active_sessions_count() == 1
        
        manager.remove_session(666666, "12345")
        assert manager.get_active_sessions_count() == 0
    
    def test_cleanup_expired(self):
        """Test cleaning up expired sessions"""
        manager = SessionManager(timeout_minutes=0)  # Expire immediately
        
        session = manager.get_session(666666, "12345")
        session.add_user_message("Test")
        
        # With timeout=0, session should be considered expired
        # get_session will automatically clear expired sessions
        session2 = manager.get_session(666666, "12345")
        assert len(session2.messages) == 0  # History cleared
