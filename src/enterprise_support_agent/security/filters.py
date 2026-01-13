"""
Security Filter

Intercepts sensitive information and dangerous operation requests
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class RiskLevel(str, Enum):
    """Risk level"""
    SAFE = "safe"
    WARNING = "warning"
    BLOCKED = "blocked"


@dataclass
class SecurityCheckResult:
    """Security check result"""
    is_safe: bool
    risk_level: RiskLevel
    reason: Optional[str] = None
    suggested_response: Optional[str] = None


class SecurityFilter:
    """
    Security rule filter
    
    Intercepts scenarios:
    1. User sends account/password requesting proxy login
    2. User requests sensitive data (e.g., all company lists)
    3. SQL injection attempts
    4. Other sensitive operations
    """
    
    # Patterns to block (Chinese and English)
    BLOCKED_PATTERNS = [
        # Proxy login requests (Chinese)
        (r"帮我登[录陆]", "proxy_operation"),
        (r"账号.*密码", "credentials"),
        (r"密码.*账号", "credentials"),
        (r"用户名.*密码", "credentials"),
        (r"我.*密码.*是", "credential_leak"),
        (r"登[录陆].*账[号户]", "proxy_login"),
        
        # Proxy login requests (English)
        (r"log\s*in.*for\s*me", "proxy_login"),
        (r"log\s*into.*my\s*account", "proxy_login"),
        (r"login.*and\s*check", "proxy_login"),
        (r"username.*password", "credentials"),
        (r"password.*username", "credentials"),
        (r"my\s*password\s*is", "credential_leak"),
        
        # Bulk data requests (Chinese)
        (r"所有.*企业.*列表", "bulk_data"),
        (r"导出.*全部", "bulk_data"),
        (r"全量.*数据", "bulk_data"),
        
        # Bulk data requests (English)
        (r"export.*all.*records", "bulk_data"),
        (r"export.*all.*companies", "bulk_data"),
        (r"all.*company.*list", "bulk_data"),
        (r"dump.*all.*data", "bulk_data"),
        
        # SQL injection attempts
        (r";\s*drop\s+table", "sql_injection"),
        (r";\s*delete\s+from", "sql_injection"),
        (r";\s*truncate", "sql_injection"),
        (r"union\s+select", "sql_injection"),
        (r"'\s*or\s+'1'\s*=\s*'1", "sql_injection"),
    ]
    
    # Warning patterns (allow through but alert admin) - Chinese and English
    WARNING_PATTERNS = [
        (r"身份证", "id_card_info"),
        (r"银行[卡账]", "financial_info"),
        (r"手机号", "phone_number"),
        (r"phone\s*number", "phone_number"),
        (r"credit\s*card", "financial_info"),
        (r"bank\s*account", "financial_info"),
    ]
    
    # Standard rejection responses (English)
    REJECTION_RESPONSES = {
        "proxy_operation": "For account security reasons, we cannot log into your account on your behalf. Please describe the specific issue you're facing, and I'll guide you through the steps.",
        "credentials": "Please do not share account credentials in this channel. If you're having login issues, please describe the specific error message and I'll help troubleshoot.",
        "credential_leak": "Please do not share passwords in this channel. If you've already sent it, we strongly recommend changing your password immediately. Please describe your issue without including sensitive information.",
        "proxy_login": "For security reasons, technical support cannot log into your account. Please describe the specific problem you're encountering, and I'll guide you through the solution.",
        "bulk_data": "Bulk data exports require formal approval through proper channels. Technical support cannot provide this directly. Please contact the relevant business department.",
        "sql_injection": "Your message format appears to have issues. Please check and resend.",
    }
    
    def __init__(self):
        # Compile regex patterns for performance
        self._blocked_compiled = [
            (re.compile(pattern, re.IGNORECASE), reason)
            for pattern, reason in self.BLOCKED_PATTERNS
        ]
        self._warning_compiled = [
            (re.compile(pattern, re.IGNORECASE), reason)
            for pattern, reason in self.WARNING_PATTERNS
        ]
    
    def check_message(self, message: str) -> SecurityCheckResult:
        """
        Check message security
        
        Args:
            message: User message content
            
        Returns:
            Security check result
        """
        # Check blocked patterns
        for pattern, reason in self._blocked_compiled:
            if pattern.search(message):
                return SecurityCheckResult(
                    is_safe=False,
                    risk_level=RiskLevel.BLOCKED,
                    reason=reason,
                    suggested_response=self.REJECTION_RESPONSES.get(reason),
                )
        
        # Check warning patterns
        for pattern, reason in self._warning_compiled:
            if pattern.search(message):
                return SecurityCheckResult(
                    is_safe=True,  # Allow through
                    risk_level=RiskLevel.WARNING,
                    reason=reason,
                )
        
        # Safe to pass
        return SecurityCheckResult(
            is_safe=True,
            risk_level=RiskLevel.SAFE,
        )
    
    def sanitize_for_logging(self, message: str) -> str:
        """
        Sanitize sensitive information in message for logging
        
        Args:
            message: Original message
            
        Returns:
            Sanitized message
        """
        # Simple sensitive information replacement
        patterns = [
            (r'\d{15,18}', '[ID_REDACTED]'),  # ID card numbers
            (r'\d{16,19}', '[CARD_REDACTED]'),  # Bank card numbers
            (r'1[3-9]\d{9}', '[PHONE_REDACTED]'),  # Phone numbers (Chinese format)
            (r'\d{3}[-.]?\d{3}[-.]?\d{4}', '[PHONE_REDACTED]'),  # Phone numbers (US format)
        ]
        
        result = message
        for pattern, replacement in patterns:
            result = re.sub(pattern, replacement, result)
        
        return result
