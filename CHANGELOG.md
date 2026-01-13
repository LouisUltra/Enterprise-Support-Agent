# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-01-13

### Added

#### Core Features
- **Human-in-the-Loop Architecture**: Innovative architecture combining AI intelligence with human judgment for secure data access
- **Multi-LLM Support**: Support for Gemini, Qwen, DeepSeek, Kimi, and Doubao models
- **IM Platform Integration**: Built on NoneBot2 with support for QQ, WeChat, and other platforms
- **Knowledge Base Management**: Local knowledge base system with dynamic learning capabilities
- **Security Filtering**: Built-in sensitive information detection and SQL injection protection
- **Session Management**: Intelligent context management with multi-user concurrency support
- **Message Buffering**: Automatic merging of consecutive messages for improved UX

#### Documentation
- Comprehensive Chinese README with architecture diagrams
- Complete English README for international users
- Migration guide for transitioning from other customer service systems
- Contributing guidelines for open-source contributors
- Detailed knowledge base examples (5 files)
- Generic system prompt template

#### Development Tools
- Docker support with multi-stage builds
- Docker Compose configuration for easy deployment
- Comprehensive test suite with 24 passing tests
- Type hints throughout codebase
- Security filter with bilingual support (Chinese/English)

#### Configuration
- Flexible environment-based configuration
- Support for multiple LLM providers
- Optional database integration
- Customizable behavior settings
- Example configuration file with detailed comments

### Changed
- Initial release as open-source generic enterprise framework
- Designed with modular architecture using `enterprise_support_agent` namespace
- Updated configuration keys to generic naming (e.g., `*_db_*` → `enterprise_db_*`)
- Transformed domain-specific knowledge base files into 5 generic examples
- Converted system prompt to English generic template
- Updated all docstrings and comments to English

### Security
- Implemented comprehensive security filtering
- Added SQL injection protection
- Sensitive information detection and sanitization
- Bulk data request blocking
- Password and credential leak prevention

### Infrastructure
- Multi-stage Docker build for optimized images
- Non-root container user for security
- Health checks for container monitoring
- Resource limits configuration
- Logging configuration

## [Unreleased]

### Planned Features
- Support for additional LLM models (Claude, GPT-4)
- Web management interface
- Multi-language support (Japanese, Korean)
- Voice message support
- Visual knowledge base editor
- Performance monitoring dashboard
- Plugin system for extensibility

---

## Version History

### Version Numbering

We use [Semantic Versioning](https://semver.org/):
- **MAJOR** version for incompatible API changes
- **MINOR** version for backwards-compatible functionality additions
- **PATCH** version for backwards-compatible bug fixes

### Release Notes Format

Each release includes:
- **Added**: New features
- **Changed**: Changes in existing functionality
- **Deprecated**: Soon-to-be removed features
- **Removed**: Removed features
- **Fixed**: Bug fixes
- **Security**: Security improvements

---

For more details on each release, see the [GitHub Releases](https://github.com/yourusername/enterprise-support-agent/releases) page.
