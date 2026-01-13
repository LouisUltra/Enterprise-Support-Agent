# Enterprise-Support-Agent

> LLM-Powered Human-in-the-Loop Customer Service Framework

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-passing-brightgreen.svg)](tests/)

English | [简体中文](README.md)

## 📖 Introduction

Enterprise-Support-Agent is an innovative enterprise-grade intelligent customer service framework featuring a **Human-in-the-Loop** architecture. Rather than fully automating customer service with AI, it perfectly combines AI's intelligent response capabilities with human professional judgment, making it ideal for enterprise scenarios requiring access to sensitive data or critical operations.

### 🎯 Core Innovation: Agent-Initiated Retrieval

Traditional AI customer service systems either rely entirely on AI (potential security risks) or entirely on humans (inefficient). This framework offers a third approach: **Agent actively requests data, humans only execute**.

```
User Question → AI Analysis → Need Data Query?
                          ├─ No → AI responds directly
                          └─ Yes → AI generates SQL/operation command → Suspend request
                                                                          ↓
                                                                Human executes and returns results
                                                                          ↓
                                                                AI automatically generates final response
```

**Key Advantages**:
- 🔒 **Data Security**: Sensitive database access remains with humans, AI has no direct access
- ⚡ **Efficient Response**: Common questions answered instantly by AI, no human intervention needed
- 🎯 **Precise Queries**: AI generates accurate SQL queries or operation commands, humans only execute and return results
- 🤖 **Agent-Led**: AI proactively determines when data is needed and generates specific query commands, rather than passively waiting for review
- 🔄 **Flexible Scaling**: Adjust human-AI boundaries based on enterprise security policies

**This solves the security contradiction of LLMs being unable to directly connect to internal core databases.**

### ✨ Key Features

- **🤖 Multi-Model Support**: Supports mainstream LLMs including Gemini, Qwen, DeepSeek, Kimi, Doubao
- **💬 IM Integration**: Built on NoneBot2, supports QQ, WeChat, and other IM platforms
- **📚 Knowledge Base Management**: Local knowledge base + dynamic learning mechanism
- **🔐 Security Filtering**: Built-in sensitive information detection and SQL injection protection
- **📊 Session Management**: Intelligent session context management with multi-user concurrency support
- **🎨 Message Buffering**: Automatic merging of consecutive messages for better UX
- **🔍 Database Queries**: Optional database integration with human-assisted queries
- **📝 Continuous Learning**: Records human corrections and experiences for ongoing improvement

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                         User Layer                           │
│              (QQ Groups, WeChat, Slack, etc.)                │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                  Message Access Layer                        │
│              (NoneBot2 + OneBot)                            │
│         • Message receiving & sending                        │
│         • Message buffering & merging                        │
│         • Image processing                                   │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                   Security Filter Layer                      │
│         • Sensitive information detection                    │
│         • SQL injection protection                           │
│         • Bulk data request blocking                         │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│                   AI Agent Layer                             │
│         ┌──────────────────────────────┐                    │
│         │   Response Mode Engine        │                    │
│         │  • Direct response mode       │                    │
│         │  • Human query mode           │                    │
│         │  • Boundary definition mode   │                    │
│         └──────────┬───────────────────┘                    │
│                    │                                         │
│         ┌──────────▼───────────────────┐                    │
│         │   Knowledge Base Retrieval    │                    │
│         │  • Local knowledge base       │                    │
│         │  • Learning knowledge base    │                    │
│         │  • Human experience base      │                    │
│         └──────────┬───────────────────┘                    │
│                    │                                         │
│         ┌──────────▼───────────────────┐                    │
│         │   LLM Inference               │                    │
│         │  • Multi-model support        │                    │
│         │  • Context management         │                    │
│         │  • Streaming output           │                    │
│         └──────────┬───────────────────┘                    │
└────────────────────┼────────────────────────────────────────┘
                     │
        ┌────────────┴────────────┐
        │                         │
┌───────▼────────┐      ┌────────▼──────────┐
│  Direct Reply  │      │  Generate Query    │
│  to User       │      │  (Send to Human)   │
└────────────────┘      └────────┬──────────┘
                                 │
                        ┌────────▼──────────┐
                        │   Human Executes   │
                        │  • Database query  │
                        │  • Backend ops     │
                        │  • Return results  │
                        └────────┬──────────┘
                                 │
                        ┌────────▼──────────┐
                        │  AI Integrates     │
                        │  & Replies         │
                        └───────────────────┘
```

### Human-in-the-Loop Sequence Diagram

The following sequence diagram illustrates the Agent-Initiated Retrieval workflow:

```mermaid
sequenceDiagram
    participant User as User
    participant Agent as AI Agent
    participant Human as Human Staff
    participant DB as Business Database

    User->>Agent: Can you check the status of order PO20260101?
    Agent->>Agent: Analyze intent (Need database query?)
    Agent->>Agent: Generate SQL query command
    
    Note over Agent: [Suspend Request]<br/>Generate internal command
    
    Agent-->>Human: [INTERNAL COMMAND]<br/>SQL: SELECT order_id, status, updated_at<br/>FROM orders WHERE order_id = 'PO20260101'<br/>Backend Path: Order Management → Order Search
    Agent-->>User: Please wait, checking your order information...
    
    Note right of Human: Human verifies permissions<br/>and executes query
    
    Human->>DB: Execute SQL query
    DB-->>Human: Return results:<br/>{order_id: "PO20260101",<br/>status: "Shipped",<br/>updated_at: "2026-01-02 10:30"}
    
    Human-->>Agent: Return query results (JSON)
    
    Agent->>Agent: Integrate data and generate response
    Agent->>User: Your order PO20260101 is currently "Shipped",<br/>Updated: 2026-01-02 10:30
    
    Note over User,Agent: Complete closed loop
```

**Key Features**:
- Agent proactively generates specific SQL statements, not vague "help me check"
- Humans only need to execute commands and return results, no need to understand business logic
- Agent automatically converts structured data into user-friendly natural language responses

## 🚀 Quick Start

### Requirements

- Python 3.11+
- At least one LLM API configured:
  - Gemini API
  - Alibaba Cloud Qwen API
  - ByteDance Doubao API
  - Moonshot Kimi API
  - DeepSeek API
- (Optional) IM platform: QQ, WeChat, etc.
- (Optional) Enterprise database access

> **💡 Mock Mode**: This project includes a built-in Mock database mode. The Agent generates real SQL statements (e.g., Oracle SQL), and the Mock engine intercepts and simulates returning virtual data. **You can experience the complete human-in-the-loop workflow without configuring a real database**. This allows the project to run and demonstrate immediately, while also being a security best practice for production environments.

### Installation

1. **Clone the repository**

```bash
git clone https://github.com/LouisUltra/Enterprise-Support-Agent.git
cd enterprise-support-agent
```

2. **Create virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate  # Windows
```

3. **Install dependencies**

```bash
pip install -e .
```

4. **Configure environment variables**

Copy the example configuration and edit:

```bash
cp .env.example .env
```

Edit `.env` file and configure at least one LLM model:

```env
# Select active model
ACTIVE_MODEL=qwen

# Configure Qwen (example)
QWEN_API_KEY=your_qwen_api_key_here
QWEN_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL=qwen-vl-max

# Configure IM platform (optional)
ONEBOT_WS_URLS=["ws://127.0.0.1:3001"]
QQ_GROUPS=[123456789]
ADMIN_QQ=987654321
```

5. **Prepare knowledge base**

Copy example files from `knowledge_base_examples/` and customize for your business:

```bash
# Example files are for reference only, customize for your business
cp -r knowledge_base_examples/* your_knowledge_base/
```

6. **Run tests**

```bash
pytest tests/ -v
```

7. **Start the service**

```bash
python -m enterprise_support_agent
```

## 📚 User Guide

### Basic Configuration

#### 1. LLM Model Configuration

Configure your chosen LLM model in `.env`:

```env
# Currently active model
ACTIVE_MODEL=qwen

# Qwen configuration
QWEN_API_KEY=sk-xxxxx
QWEN_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL=qwen-vl-max
```

Supported models:
- **Gemini**: Google's multimodal model
- **Qwen**: Alibaba Cloud Qwen with vision understanding
- **DeepSeek**: Cost-effective open-source model
- **Kimi**: Moonshot's long-context model
- **Doubao**: ByteDance's Doubao model

#### 2. Knowledge Base Configuration

Knowledge base files are stored in `knowledge_base_examples/` (configurable):

```
knowledge_base_examples/
├── 01_Database_Query_Guide.md      # Database query guide
├── 02_Platform_Operations.md       # Platform operations manual
├── 03_API_Integration.md           # API integration docs
├── 04_Common_Issues.md             # Common issues FAQ
└── 05_Security_Guidelines.md       # Security guidelines
```

**Customization Tips**:
1. Replace generic terms with your actual business terminology
2. Add your database schema and common queries
3. Include your API documentation and error codes
4. Document your business processes and operational procedures

#### 3. System Prompt Configuration

System prompt is located at `prompts/system_prompt.md`, defining AI behavior:

- **Response Modes**: Direct reply vs human query
- **Knowledge Base Usage**: How to retrieve and reference knowledge
- **Security Boundaries**: Which requests to reject or escalate

**Customization Points**:
- Adjust response tone and style
- Define your business boundaries
- Add scenario-specific handling rules

### Human-in-the-Loop Workflow

#### Scenario 1: Common Questions (AI Direct Response)

```
User: "What does API error 401 mean?"
  ↓
AI: Search knowledge base → Find answer
  ↓
AI: "Error 401 indicates authentication failure. Please check:
     1. Is your API Key correct?
     2. Has your API Key expired?
     3. Does the request header include correct Authorization?"
```

#### Scenario 2: Data Query Needed (Human-in-the-Loop)

```
User: "Can you check the status of order PO20260101?"
  ↓
AI: Analyze → Database query needed
  ↓
AI: Generate internal instruction (send to human staff):
    [INTERNAL QUERY REQUEST]
    1. Intent: Check order status
    2. SQL: SELECT order_id, status, updated_at 
            FROM orders WHERE order_id = 'PO20260101'
    3. Admin Path: Order Management → Order Search
    4. Response Strategy: Inform user based on status
  ↓
Human: Execute SQL → Return results
  ↓
AI: Integrate results and reply to user:
    "Your order PO20260101 is currently 'Shipped',
     Updated: 2026-01-02 10:30"
```

#### Scenario 3: Out of Scope (Boundary Definition)

```
User: "When will I receive payment?"
  ↓
AI: Determine → Financial/business question
  ↓
AI: "This falls under financial settlement, which technical
     support cannot query. Please contact the finance department
     or check official announcements."
```

### Advanced Features

#### 1. Database Integration (Optional)

If your security policy allows, configure database connection:

```env
# Enterprise database configuration
ENTERPRISE_DB_HOST=your-db-host
ENTERPRISE_DB_PORT=1521
ENTERPRISE_DB_USER=readonly_user
ENTERPRISE_DB_PASSWORD=your_password
ENTERPRISE_DB_NAME=your_database

# Auto-execute SQL (use with caution)
AUTO_EXECUTE_SQL=false
DB_MAX_ROWS=100
```

**Security Recommendations**:
- Use read-only accounts
- Limit query result rows
- Keep `AUTO_EXECUTE_SQL=false`, let humans review before execution

#### 2. Continuous Learning Mechanism

The system automatically records information for continuous improvement:

- **Human Corrections** (`data/corrections.md`): Records AI errors and correct answers
- **Human Experience** (`data/human_experience.md`): Records special cases handled by humans
- **Core Rules** (`data/redlines.md`): Manually maintained critical rules

These files are referenced in subsequent conversations to help AI improve continuously.

#### 3. Session Management

- **Session Timeout**: Default 30 minutes of inactivity auto-clears
- **Context Retention**: Keeps last 20 messages as context
- **Multi-user Isolation**: Different users' sessions are completely independent

Configuration:

```env
SESSION_TIMEOUT_MINUTES=30
MESSAGE_BUFFER_SECONDS=45
```

## 🔧 Development Guide

### Project Structure

```
enterprise-support-agent/
├── src/enterprise_support_agent/
│   ├── bot/                    # Bot core
│   │   ├── agent.py           # AI agent
│   │   └── message_buffer.py  # Message buffer
│   ├── context/               # Session management
│   │   └── session.py         # Session storage
│   ├── database/              # Database integration
│   │   └── enterprise_query.py
│   ├── llm/                   # LLM interfaces
│   │   ├── base.py           # Base interface
│   │   ├── gemini.py         # Gemini implementation
│   │   ├── qwen.py           # Qwen implementation
│   │   └── ...
│   ├── security/              # Security module
│   │   └── filters.py        # Security filters
│   └── config.py             # Configuration management
├── tests/                     # Test cases
├── knowledge_base_examples/   # Knowledge base examples
├── prompts/                   # System prompts
├── data/                      # Runtime data
└── pyproject.toml            # Project configuration
```

### Adding New LLM Models

1. Create new file in `src/enterprise_support_agent/llm/`
2. Inherit from `BaseLLM` class
3. Implement `generate()` and `generate_stream()` methods
4. Add configuration in `config.py`

Example:

```python
from .base import BaseLLM, Message

class YourLLM(BaseLLM):
    def __init__(self, api_key: str, api_base: str, model: str):
        self.api_key = api_key
        self.api_base = api_base
        self.model = model
    
    async def generate(self, messages: list[Message]) -> str:
        # Implement your LLM call logic
        pass
    
    async def generate_stream(self, messages: list[Message]):
        # Implement streaming output
        pass
```

### Custom Security Rules

Edit `src/enterprise_support_agent/security/filters.py`:

```python
BLOCKED_PATTERNS = [
    # Add your blocking rules
    (r"your_pattern", "reason"),
]

WARNING_PATTERNS = [
    # Add your warning rules
    (r"your_pattern", "reason"),
]
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test
pytest tests/test_security.py -v

# View coverage
pytest tests/ --cov=enterprise_support_agent --cov-report=html
```

## 🐳 Deployment Guide

### Docker Deployment (Recommended)

1. **Build image**

```bash
docker build -t enterprise-support-agent:latest .
```

2. **Run container**

```bash
docker run -d \
  --name support-agent \
  -v $(pwd)/.env:/app/.env \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/knowledge_base:/app/knowledge_base \
  enterprise-support-agent:latest
```

### Docker Compose Deployment

```bash
docker-compose up -d
```

### Production Recommendations

1. **Use process manager** (systemd, supervisor)
2. **Configure log rotation**
3. **Set up monitoring and alerts**
4. **Regular data directory backups**
5. **Use reverse proxy** (Nginx)

## 🤝 Contributing

We welcome all forms of contributions!

### How to Contribute

1. Fork this project
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open Pull Request

### Contribution Types

- 🐛 Report bugs
- ✨ Propose new features
- 📝 Improve documentation
- 🎨 Optimize code
- 🌐 Add translations
- 🧪 Write tests

See [CONTRIBUTING.md](CONTRIBUTING.md) for details

## 📄 License

This project is licensed under the MIT License - see [LICENSE](LICENSE) file for details

## 🙏 Acknowledgments

- [NoneBot2](https://github.com/nonebot/nonebot2) - Excellent Python async bot framework
- [OneBot](https://github.com/botuniverse/onebot) - Unified chatbot application interface standard
- All LLM providers: Google Gemini, Alibaba Cloud Qwen, DeepSeek, Moonshot, ByteDance Doubao

## 📞 Contact

- Project Homepage: https://github.com/LouisUltra/Enterprise-Support-Agent
- Issue Tracker: https://github.com/LouisUltra/Enterprise-Support-Agent/issues
- Discussions: https://github.com/LouisUltra/Enterprise-Support-Agent/discussions

## 🗺️ Roadmap

- [ ] Support more LLM models (Claude, GPT-4, etc.)
- [ ] Web management interface
- [ ] Multi-language support (English, Japanese, etc.)
- [ ] Voice message support
- [ ] Visual knowledge base editor
- [ ] Performance monitoring dashboard
- [ ] Plugin system

---

**If this project helps you, please give us a ⭐️ Star!**
