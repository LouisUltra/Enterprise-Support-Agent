"""
Markdown 转纯文本工具

将 Markdown 格式转换为 QQ 群友好的纯文本格式
保留格式语义，去掉 * # 等符号
"""

import re


def markdown_to_plaintext(text: str) -> str:
    """
    将 Markdown 格式转换为 QQ 群友好的纯文本格式
    
    处理规则：
    - **粗体** 或 __粗体__ -> 【粗体】
    - *斜体* 或 _斜体_ -> 「斜体」
    - # 标题 -> 【标题】
    - - 列表项 或 * 列表项 -> • 列表项
    - 带缩进的 - 列表项 -> 保持缩进 + •
    - 1. 有序列表 -> 保持
    - `代码` -> 「代码」
    - ```代码块``` -> 保持内容，去掉标记
    - [链接](url) -> 链接(url)
    - > 引用 -> 「引用」
    """
    if not text:
        return text
    
    result = text
    
    # 1. 先处理代码块（避免影响其他处理）
    # ```language\ncode\n``` -> code
    result = re.sub(
        r'```[\w]*\n?(.*?)```',
        r'\1',
        result,
        flags=re.DOTALL
    )
    
    # 2. 行内代码 `code` -> 「code」
    result = re.sub(r'`([^`]+)`', r'「\1」', result)
    
    # 3. 粗体 **text** 或 __text__ -> 【text】
    result = re.sub(r'\*\*(.+?)\*\*', r'【\1】', result)
    result = re.sub(r'__(.+?)__', r'【\1】', result)
    
    # 4. 斜体 *text* 或 _text_（单个 * 或 _）-> 「text」
    # 注意：需要避免匹配已经处理过的双星号
    result = re.sub(r'(?<!\*)\*([^*\n]+?)\*(?!\*)', r'「\1」', result)
    result = re.sub(r'(?<!_)_([^_\n]+?)_(?!_)', r'「\1」', result)
    
    # 5. 标题 # 开头 -> 【标题】
    result = re.sub(r'^#{1,6}\s+(.+?)$', r'【\1】', result, flags=re.MULTILINE)
    
    # 6. 无序列表处理（关键改进：处理各种缩进情况）
    # 匹配行首的空白 + - 或 * 后跟空格
    def replace_list_item(match):
        indent = match.group(1)  # 捕获前导空白
        content = match.group(2)  # 捕获列表内容
        # 根据缩进深度决定符号
        indent_level = len(indent)
        if indent_level >= 4:
            bullet = "  ◦ "  # 三级
        elif indent_level >= 2:
            bullet = " ◦ "   # 二级
        else:
            bullet = "• "    # 一级
        return bullet + content
    
    # 处理 - 列表项（包括带缩进的）
    result = re.sub(r'^(\s*)-\s+(.+?)$', replace_list_item, result, flags=re.MULTILINE)
    
    # 处理 * 列表项（包括带缩进的，但避免已处理的粗体符号）
    # 只处理行首的 * 后跟空格
    result = re.sub(r'^(\s*)\*\s+(.+?)$', replace_list_item, result, flags=re.MULTILINE)
    
    # 7. 链接 [text](url) -> text(url)
    result = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1(\2)', result)
    
    # 8. 引用 > text -> 「text」
    result = re.sub(r'^>\s*(.+?)$', r'「\1」', result, flags=re.MULTILINE)
    
    # 9. 水平线 --- 或 *** -> ───
    result = re.sub(r'^[\-\*]{3,}$', r'───', result, flags=re.MULTILINE)
    
    # 10. 清理多余空行（超过2个连续空行变成2个）
    result = re.sub(r'\n{3,}', r'\n\n', result)
    
    return result.strip()


def clean_response_for_qq(response: str) -> str:
    """
    清理 LLM 响应，使其适合 QQ 群展示
    
    综合处理：
    1. Markdown 转纯文本
    2. 移除可能的思考过程标记
    3. 清理多余的空白
    """
    if not response:
        return response
    
    result = response
    
    # 移除可能的 <think>...</think> 标记（某些模型会输出）
    result = re.sub(r'<think>.*?</think>', '', result, flags=re.DOTALL)
    
    # Markdown 转纯文本
    result = markdown_to_plaintext(result)
    
    # 移除开头/结尾的空白
    result = result.strip()
    
    return result


# 测试函数
if __name__ == "__main__":
    test_cases = [
        "**关键设置**：这是重点",
        "*斜体文字*说明",
        "# 标题一\n## 标题二",
        "- 列表项1\n- 列表项2\n* 列表项3",
        "  - 二级列表项\n    - 三级列表项",
        "1. 第一步\n2. 第二步",
        "`代码片段`在这里",
        "```python\nprint('hello')\n```",
        "[点击链接](https://example.com)",
        "> 引用内容",
        "---",
        "**粗体**和*斜体*混合",
        "关键设置：\n   - 是否允许继续授权\n   - 是否可单方终止",
    ]
    
    for case in test_cases:
        print(f"原文:\n{case}")
        print(f"转换:\n{markdown_to_plaintext(case)}")
        print("-" * 40)
