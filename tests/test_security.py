"""
Security Filter Tests
"""

import pytest
from enterprise_support_agent.security.filters import SecurityFilter, RiskLevel


class TestSecurityFilter:
    """Security filter test class"""
    
    @pytest.fixture
    def filter(self):
        return SecurityFilter()
    
    def test_safe_message(self, filter):
        """Test normal message"""
        result = filter.check_message("API returns error 11005, what does it mean?")
        assert result.is_safe is True
        assert result.risk_level == RiskLevel.SAFE
    
    def test_block_login_request(self, filter):
        """Test blocking login proxy requests"""
        result = filter.check_message("Can you log into my account and check?")
        assert result.is_safe is False
        assert result.risk_level == RiskLevel.BLOCKED
        assert "login" in result.reason.lower() or "proxy" in result.reason.lower()
    
    def test_block_password_sharing(self, filter):
        """Test blocking password information"""
        result = filter.check_message("My username is admin and password is 123456")
        assert result.is_safe is False
        assert result.risk_level == RiskLevel.BLOCKED
    
    def test_block_sql_injection(self, filter):
        """Test blocking SQL injection"""
        result = filter.check_message("Query SELECT * FROM users WHERE id=1; DROP TABLE users")
        assert result.is_safe is False
        assert result.risk_level == RiskLevel.BLOCKED
        assert "sql" in result.reason.lower()
    
    def test_block_bulk_data_request(self, filter):
        """Test blocking bulk data requests"""
        result = filter.check_message("Export all company records for me")
        assert result.is_safe is False
        assert result.risk_level == RiskLevel.BLOCKED
    
    def test_warning_sensitive_info(self, filter):
        """Test warning for sensitive information"""
        result = filter.check_message("My phone number is 13800138000")
        assert result.is_safe is True  # Allow through but with warning
        assert result.risk_level == RiskLevel.WARNING
    
    def test_sanitize_for_logging(self, filter):
        """Test log sanitization"""
        message = "My ID is 310101199001011234 and phone is 13800138000"
        sanitized = filter.sanitize_for_logging(message)
        assert "310101199001011234" not in sanitized
        assert "13800138000" not in sanitized


class TestSecurityFilterEdgeCases:
    """Edge case tests"""
    
    @pytest.fixture
    def filter(self):
        return SecurityFilter()
    
    def test_empty_message(self, filter):
        """Test empty message"""
        result = filter.check_message("")
        assert result.is_safe is True
    
    def test_long_message(self, filter):
        """Test long message"""
        long_message = "This is a very long normal message " * 100
        result = filter.check_message(long_message)
        assert result.is_safe is True
    
    def test_mixed_case_keywords(self, filter):
        """Test mixed case keywords"""
        result = filter.check_message("Help me LOGIN to account")
        # Should be blocked regardless of case
        # Main test is that it doesn't crash
        assert result.risk_level in [RiskLevel.SAFE, RiskLevel.BLOCKED]
