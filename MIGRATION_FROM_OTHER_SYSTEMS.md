# Migration Guide: From Other Customer Service Systems

This guide helps you migrate from other customer service systems to the Enterprise-Support-Agent framework.

## Overview

Enterprise-Support-Agent is a flexible, LLM-powered human-in-the-loop customer service framework. This guide will help you transition from your existing system while maintaining business continuity.

## Pre-Migration Checklist

Before starting the migration, ensure you have:

- [ ] Documented your current system's architecture
- [ ] Identified all integration points (databases, APIs, IM platforms)
- [ ] Backed up all configuration files and data
- [ ] Listed all custom features and workflows
- [ ] Reviewed security and compliance requirements
- [ ] Planned a rollback strategy

## Migration Steps

### Step 1: Environment Setup

1. **Install Enterprise-Support-Agent**

```bash
git clone https://github.com/LouisUltra/Enterprise-Support-Agent.git
cd enterprise-support-agent
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
pip install -e .
```

2. **Configure Environment Variables**

```bash
cp .env.example .env
# Edit .env with your settings
```

Key configuration areas:
- LLM provider (Gemini, Qwen, DeepSeek, Kimi, Doubao)
- IM platform (QQ, WeChat, etc.)
- Database connection (optional)
- Security settings

### Step 2: Knowledge Base Migration

#### Analyze Your Current Knowledge Base

1. **Identify knowledge sources:**
   - FAQ documents
   - Operation manuals
   - API documentation
   - Troubleshooting guides
   - Security policies

2. **Review example templates:**

```
knowledge_base_examples/
├── 01_Database_Query_Guide.md      # Database query patterns
├── 02_Platform_Operations.md       # Platform operations
├── 03_API_Integration.md           # API integration guide
├── 04_Common_Issues.md             # Common troubleshooting
└── 05_Security_Guidelines.md       # Security best practices
```

3. **Create your knowledge base:**

```bash
mkdir -p my_knowledge_base
cp -r knowledge_base_examples/* my_knowledge_base/
```

4. **Customize content:**
   - Replace generic terms with your business terminology
   - Add your database schema and common queries
   - Include your API endpoints and error codes
   - Document your specific workflows

5. **Update configuration:**

```env
# In .env file
KNOWLEDGE_BASE_DIR=my_knowledge_base
```

#### Knowledge Base Best Practices

- **Use clear headings:** Organize content with markdown headers
- **Include examples:** Provide concrete examples for common scenarios
- **Keep it updated:** Regularly review and update content
- **Use consistent terminology:** Maintain a glossary of terms
- **Structure logically:** Group related information together

### Step 3: System Prompt Customization

The system prompt defines your AI agent's behavior and personality.

1. **Review the default prompt:**

```bash
cat prompts/system_prompt.md
```

2. **Customize for your use case:**

```markdown
# Key areas to customize:

## Response Style
- Tone (formal/casual)
- Language preferences
- Brand voice

## Business Rules
- What questions to answer directly
- When to request human assistance
- What topics are out of scope

## Knowledge Base Usage
- How to cite sources
- When to search knowledge base
- How to handle missing information

## Security Boundaries
- What data can be accessed
- What operations require approval
- Privacy and compliance rules
```

3. **Test your prompt:**
   - Start with small changes
   - Test with real user queries
   - Iterate based on results

### Step 4: Database Integration (Optional)

If your system requires database access:

1. **Configure database connection:**

```env
# Enterprise database configuration
ENTERPRISE_DB_HOST=your-db-host
ENTERPRISE_DB_PORT=1521
ENTERPRISE_DB_USER=readonly_user
ENTERPRISE_DB_PASSWORD=your_password
ENTERPRISE_DB_NAME=your_database

# Security settings
AUTO_EXECUTE_SQL=false  # Recommended: keep human in the loop
DB_MAX_ROWS=100
```

2. **Security recommendations:**
   - Use read-only database accounts
   - Limit query result sizes
   - Keep `AUTO_EXECUTE_SQL=false` for human review
   - Log all database queries
   - Implement query timeouts

3. **Test database connectivity:**

```bash
python -c "from enterprise_support_agent.database.enterprise_query import EnterpriseDatabase; print('Connection test')"
```

### Step 5: IM Platform Integration

Configure your instant messaging platform:

1. **For QQ (via OneBot):**

```env
ONEBOT_WS_URLS=["ws://127.0.0.1:3001"]
QQ_GROUPS=[123456789, 987654321]
ADMIN_QQ=your_admin_qq
```

2. **For other platforms:**
   - Check NoneBot2 adapter documentation
   - Install required adapters
   - Configure connection settings

3. **Test messaging:**
   - Send a test message
   - Verify bot receives and responds
   - Check message buffering works

### Step 6: Security Configuration

Review and customize security filters:

1. **Edit security rules:**

```python
# src/enterprise_support_agent/security/filters.py

BLOCKED_PATTERNS = [
    # Add your patterns
    (r"your_sensitive_pattern", "reason"),
]

WARNING_PATTERNS = [
    # Add warning patterns
    (r"your_warning_pattern", "reason"),
]
```

2. **Test security filters:**

```bash
pytest tests/test_security.py -v
```

### Step 7: Testing and Validation

1. **Run all tests:**

```bash
pytest tests/ -v
```

2. **Manual testing checklist:**
   - [ ] Bot connects to IM platform
   - [ ] Receives and processes messages
   - [ ] Knowledge base queries work
   - [ ] Security filters activate correctly
   - [ ] Database queries work (if configured)
   - [ ] Human-in-the-loop workflow functions
   - [ ] Session management works
   - [ ] Message buffering works

3. **Load testing (optional):**
   - Test with multiple concurrent users
   - Verify session isolation
   - Check memory usage
   - Monitor response times

### Step 8: Gradual Rollout

1. **Pilot phase:**
   - Deploy to small user group
   - Monitor closely
   - Gather feedback
   - Fix issues quickly

2. **Expand gradually:**
   - Increase user base incrementally
   - Continue monitoring
   - Refine knowledge base
   - Optimize performance

3. **Full deployment:**
   - Deploy to all users
   - Maintain old system as backup
   - Monitor for issues
   - Collect user feedback

## Common Migration Scenarios

### Scenario 1: Migrating from Rule-Based System

**Challenges:**
- Converting rigid rules to flexible AI responses
- Maintaining consistency
- Training AI on edge cases

**Solutions:**
- Document all existing rules in knowledge base
- Use system prompt to enforce critical rules
- Implement security filters for must-block scenarios
- Test extensively with historical queries

### Scenario 2: Migrating from Fully Automated System

**Challenges:**
- Adding human oversight
- Defining when to escalate
- Training staff on new workflow

**Solutions:**
- Start with more human involvement
- Gradually increase automation as confidence grows
- Document escalation criteria clearly
- Train staff on human-in-the-loop process

### Scenario 3: Migrating from Manual-Only System

**Challenges:**
- Staff resistance to automation
- Defining AI boundaries
- Building trust in AI responses

**Solutions:**
- Emphasize AI as assistant, not replacement
- Start with AI handling simple queries only
- Show time savings and efficiency gains
- Involve staff in knowledge base creation

## Data Migration

### User History and Context

If you need to migrate user conversation history:

1. **Export from old system:**
   - Extract conversation logs
   - Identify user sessions
   - Preserve timestamps

2. **Transform to new format:**
   - Map to Enterprise-Support-Agent session format
   - Preserve user IDs
   - Maintain conversation context

3. **Import to new system:**
   - Use session management API
   - Validate data integrity
   - Test context retrieval

### Knowledge Base Content

1. **Extract existing documentation:**
   - FAQs
   - Manuals
   - Guides
   - Policies

2. **Transform to markdown:**
   - Convert to markdown format
   - Add clear headings
   - Include examples
   - Organize logically

3. **Validate content:**
   - Review for accuracy
   - Update outdated information
   - Remove deprecated content
   - Test with AI queries

## Rollback Plan

Always have a rollback plan:

1. **Backup everything:**
```bash
# Backup current configuration
cp .env .env.backup
cp -r data/ data.backup/
cp -r my_knowledge_base/ my_knowledge_base.backup/
```

2. **Document rollback steps:**
   - How to switch back to old system
   - How to restore data
   - Who to contact for help

3. **Test rollback procedure:**
   - Practice rollback in test environment
   - Time the rollback process
   - Verify data integrity after rollback

## Performance Optimization

### Response Time Optimization

1. **Knowledge base:**
   - Keep files reasonably sized
   - Use clear structure
   - Avoid redundancy

2. **LLM configuration:**
   - Choose appropriate model for your needs
   - Balance speed vs. quality
   - Consider caching common responses

3. **Database queries:**
   - Optimize query patterns
   - Use indexes appropriately
   - Limit result sizes

### Resource Usage

1. **Memory management:**
   - Configure session timeout appropriately
   - Limit context window size
   - Monitor memory usage

2. **Concurrent users:**
   - Test with expected load
   - Configure appropriate limits
   - Monitor performance metrics

## Monitoring and Maintenance

### Key Metrics to Track

- Response time
- User satisfaction
- Human intervention rate
- Error rate
- System uptime
- Resource usage

### Regular Maintenance Tasks

- [ ] Review and update knowledge base (weekly)
- [ ] Check error logs (daily)
- [ ] Update LLM models (as available)
- [ ] Review security filters (monthly)
- [ ] Backup data (daily)
- [ ] Update dependencies (monthly)

## Troubleshooting

### Common Issues

**Issue: Bot not responding**
- Check IM platform connection
- Verify bot is running
- Check logs for errors
- Test network connectivity

**Issue: Incorrect responses**
- Review knowledge base content
- Check system prompt
- Verify LLM model configuration
- Test with different queries

**Issue: Security filter too aggressive**
- Review blocked patterns
- Adjust sensitivity
- Test with real queries
- Document exceptions

**Issue: Database queries failing**
- Check database connection
- Verify credentials
- Test query syntax
- Check permissions

## Getting Help

If you encounter issues during migration:

1. **Documentation:**
   - [README](README.md) - Full project documentation
   - [README_EN](README_EN.md) - English documentation
   - [CONTRIBUTING](CONTRIBUTING.md) - Development guide

2. **Community:**
   - [GitHub Issues](https://github.com/LouisUltra/Enterprise-Support-Agent/issues)
   - [Discussions](https://github.com/LouisUltra/Enterprise-Support-Agent/discussions)

3. **Professional Support:**
   - Consider hiring a consultant for complex migrations
   - Engage with the community for advice
   - Share your experience to help others

## Success Criteria

Your migration is successful when:

- [ ] All critical features working
- [ ] User satisfaction maintained or improved
- [ ] Response times acceptable
- [ ] Security requirements met
- [ ] Staff trained and comfortable
- [ ] Monitoring in place
- [ ] Documentation complete
- [ ] Rollback plan tested

## Post-Migration

### Continuous Improvement

1. **Collect feedback:**
   - User surveys
   - Staff input
   - Performance metrics
   - Error analysis

2. **Iterate and improve:**
   - Update knowledge base
   - Refine system prompt
   - Optimize performance
   - Add new features

3. **Share learnings:**
   - Document lessons learned
   - Share with community
   - Help others migrate
   - Contribute improvements

## Conclusion

Migration to Enterprise-Support-Agent is a journey, not a destination. Take it step by step, test thoroughly, and don't hesitate to ask for help. The human-in-the-loop architecture provides a safety net while you build confidence in the system.

Good luck with your migration! 🚀

---

**Need help?** Open an issue or start a discussion on GitHub.
