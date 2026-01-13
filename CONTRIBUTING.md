# Contributing to Enterprise-Support-Agent

Thank you for your interest in contributing to Enterprise-Support-Agent! This document provides guidelines and instructions for contributing to the project.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [How to Contribute](#how-to-contribute)
- [Coding Standards](#coding-standards)
- [Testing Guidelines](#testing-guidelines)
- [Documentation](#documentation)
- [Pull Request Process](#pull-request-process)
- [Community](#community)

## Code of Conduct

By participating in this project, you agree to maintain a respectful and inclusive environment. We expect all contributors to:

- Use welcoming and inclusive language
- Be respectful of differing viewpoints and experiences
- Gracefully accept constructive criticism
- Focus on what is best for the community
- Show empathy towards other community members

## Getting Started

### Types of Contributions

We welcome various types of contributions:

- 🐛 **Bug Reports**: Report bugs and issues
- ✨ **Feature Requests**: Suggest new features or improvements
- 📝 **Documentation**: Improve or translate documentation
- 🎨 **Code**: Fix bugs or implement new features
- 🧪 **Tests**: Add or improve test coverage
- 🌐 **Translations**: Add support for new languages
- 💡 **Ideas**: Share ideas in discussions

### Before You Start

1. **Check existing issues**: Search for existing issues or discussions related to your contribution
2. **Create an issue**: For significant changes, create an issue first to discuss your approach
3. **Get feedback**: Wait for maintainer feedback before starting major work

## Development Setup

### Prerequisites

- Python 3.11 or higher
- Git
- Virtual environment tool (venv, conda, etc.)

### Setup Steps

1. **Fork the repository**

Click the "Fork" button on GitHub to create your own copy.

2. **Clone your fork**

```bash
git clone https://github.com/YOUR_USERNAME/enterprise-support-agent.git
cd enterprise-support-agent
```

3. **Add upstream remote**

```bash
git remote add upstream https://github.com/ORIGINAL_OWNER/enterprise-support-agent.git
```

4. **Create virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# or
.venv\Scripts\activate  # Windows
```

5. **Install dependencies**

```bash
# Install in development mode
pip install -e ".[dev]"

# Or install with all optional dependencies
pip install -e ".[dev,test,docs]"
```

6. **Install pre-commit hooks** (optional but recommended)

```bash
pip install pre-commit
pre-commit install
```

7. **Verify setup**

```bash
# Run tests
pytest tests/ -v

# Check code style
flake8 src/
black --check src/
```

## How to Contribute

### Reporting Bugs

When reporting bugs, please include:

- **Clear title**: Descriptive summary of the issue
- **Description**: Detailed description of the problem
- **Steps to reproduce**: Step-by-step instructions
- **Expected behavior**: What you expected to happen
- **Actual behavior**: What actually happened
- **Environment**: OS, Python version, package version
- **Logs**: Relevant error messages or logs
- **Screenshots**: If applicable

**Bug Report Template**:

```markdown
**Description**
A clear description of the bug.

**To Reproduce**
Steps to reproduce the behavior:
1. Configure '...'
2. Run '...'
3. See error

**Expected Behavior**
What you expected to happen.

**Environment**
- OS: [e.g., Ubuntu 22.04]
- Python: [e.g., 3.11.5]
- Package Version: [e.g., 1.0.0]

**Additional Context**
Any other relevant information.
```

### Suggesting Features

When suggesting features, please include:

- **Use case**: Why is this feature needed?
- **Proposed solution**: How should it work?
- **Alternatives**: Other approaches you've considered
- **Additional context**: Any other relevant information

### Contributing Code

1. **Create a branch**

```bash
git checkout -b feature/your-feature-name
# or
git checkout -b fix/your-bug-fix
```

Branch naming conventions:
- `feature/` - New features
- `fix/` - Bug fixes
- `docs/` - Documentation changes
- `test/` - Test additions or changes
- `refactor/` - Code refactoring

2. **Make your changes**

- Write clean, readable code
- Follow the coding standards (see below)
- Add tests for new functionality
- Update documentation as needed

3. **Commit your changes**

```bash
git add .
git commit -m "type: brief description"
```

Commit message format:
- `feat:` - New feature
- `fix:` - Bug fix
- `docs:` - Documentation changes
- `test:` - Test changes
- `refactor:` - Code refactoring
- `style:` - Code style changes
- `chore:` - Maintenance tasks

Examples:
```
feat: add support for Claude AI model
fix: resolve session timeout issue
docs: update installation instructions
test: add tests for security filter
```

4. **Push to your fork**

```bash
git push origin feature/your-feature-name
```

5. **Create Pull Request**

Go to GitHub and create a pull request from your branch to the main repository.

## Coding Standards

### Python Style Guide

We follow [PEP 8](https://pep8.org/) with some modifications:

- **Line length**: 100 characters (not 79)
- **Quotes**: Use double quotes for strings
- **Imports**: Group and sort imports (use `isort`)
- **Type hints**: Use type hints for function signatures
- **Docstrings**: Use Google-style docstrings

### Code Formatting

We use automated tools for code formatting:

```bash
# Format code with black
black src/ tests/

# Sort imports with isort
isort src/ tests/

# Check with flake8
flake8 src/ tests/
```

### Type Hints

Use type hints for better code clarity:

```python
from typing import Optional, List, Dict

def process_message(
    message: str,
    user_id: str,
    options: Optional[Dict[str, any]] = None
) -> List[str]:
    """Process a user message.
    
    Args:
        message: The message content
        user_id: User identifier
        options: Optional processing options
        
    Returns:
        List of response messages
    """
    pass
```

### Docstrings

Use Google-style docstrings:

```python
def example_function(param1: str, param2: int) -> bool:
    """Brief description of function.
    
    Longer description if needed. Can span multiple lines
    and include more details about the function's behavior.
    
    Args:
        param1: Description of param1
        param2: Description of param2
        
    Returns:
        Description of return value
        
    Raises:
        ValueError: When param2 is negative
        
    Example:
        >>> example_function("test", 5)
        True
    """
    pass
```

## Testing Guidelines

### Writing Tests

- Write tests for all new functionality
- Maintain or improve code coverage
- Use descriptive test names
- Follow the Arrange-Act-Assert pattern

```python
def test_security_filter_blocks_sql_injection():
    """Test that security filter blocks SQL injection attempts."""
    # Arrange
    filter = SecurityFilter()
    malicious_message = "SELECT * FROM users; DROP TABLE users"
    
    # Act
    result = filter.check_message(malicious_message)
    
    # Assert
    assert result.is_safe is False
    assert result.risk_level == RiskLevel.BLOCKED
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/test_security.py -v

# Run with coverage
pytest tests/ --cov=enterprise_support_agent --cov-report=html

# Run specific test
pytest tests/test_security.py::TestSecurityFilter::test_block_sql_injection -v
```

### Test Coverage

- Aim for >80% code coverage
- Focus on critical paths and edge cases
- Don't sacrifice quality for coverage numbers

## Documentation

### Documentation Types

1. **Code Documentation**: Docstrings in code
2. **User Documentation**: README, guides, tutorials
3. **API Documentation**: Auto-generated from docstrings
4. **Examples**: Working code examples

### Writing Documentation

- Use clear, concise language
- Include code examples
- Keep documentation up-to-date with code changes
- Use proper markdown formatting

### Building Documentation

```bash
# Install documentation dependencies
pip install -e ".[docs]"

# Build documentation
cd docs
make html

# View documentation
open _build/html/index.html
```

## Pull Request Process

### Before Submitting

- [ ] Code follows style guidelines
- [ ] All tests pass
- [ ] New tests added for new functionality
- [ ] Documentation updated
- [ ] Commit messages follow conventions
- [ ] Branch is up-to-date with main

### PR Description Template

```markdown
## Description
Brief description of changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Testing
Describe testing performed

## Checklist
- [ ] Code follows style guidelines
- [ ] Tests added/updated
- [ ] Documentation updated
- [ ] All tests passing

## Related Issues
Closes #123
```

### Review Process

1. **Automated checks**: CI/CD runs tests and checks
2. **Code review**: Maintainers review your code
3. **Feedback**: Address any requested changes
4. **Approval**: Once approved, PR will be merged

### After Merge

- Delete your feature branch
- Update your fork
- Celebrate! 🎉

```bash
# Update your fork
git checkout main
git pull upstream main
git push origin main

# Delete feature branch
git branch -d feature/your-feature-name
git push origin --delete feature/your-feature-name
```

## Community

### Communication Channels

- **GitHub Issues**: Bug reports and feature requests
- **GitHub Discussions**: General questions and ideas
- **Pull Requests**: Code contributions

### Getting Help

- Check existing documentation
- Search closed issues
- Ask in discussions
- Be patient and respectful

### Recognition

Contributors will be recognized in:
- README contributors section
- Release notes
- Project documentation

## Development Tips

### Useful Commands

```bash
# Update dependencies
pip install -U -e ".[dev]"

# Run linters
flake8 src/
black --check src/
isort --check src/

# Auto-fix formatting
black src/
isort src/

# Type checking
mypy src/

# Run specific test with output
pytest tests/test_security.py -v -s

# Debug test
pytest tests/test_security.py --pdb
```

### Common Issues

**Import errors after changes**:
```bash
pip install -e .
```

**Tests failing locally but passing in CI**:
- Check Python version
- Verify all dependencies installed
- Clear pytest cache: `pytest --cache-clear`

**Pre-commit hooks failing**:
```bash
pre-commit run --all-files
```

## Questions?

If you have questions not covered here:

1. Check the [README](README.md)
2. Search [existing issues](https://github.com/yourusername/enterprise-support-agent/issues)
3. Ask in [Discussions](https://github.com/yourusername/enterprise-support-agent/discussions)

Thank you for contributing to Enterprise-Support-Agent! 🚀
