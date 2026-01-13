"""
文件提取工具

从各种文档格式（docx、pdf、txt）中提取文本内容
"""

import io
from pathlib import Path
from typing import Optional


def extract_text_from_docx(file_content: bytes) -> str:
    """
    从 Word 文档提取文本
    
    Args:
        file_content: 文件二进制内容
        
    Returns:
        提取的文本内容
    """
    try:
        from docx import Document
        
        doc = Document(io.BytesIO(file_content))
        paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
        return "\n".join(paragraphs)
    except ImportError:
        return "[无法读取 Word 文档：缺少 python-docx 库]"
    except Exception as e:
        return f"[读取 Word 文档失败：{str(e)}]"


def extract_text_from_pdf(file_content: bytes) -> str:
    """
    从 PDF 文档提取文本
    
    Args:
        file_content: 文件二进制内容
        
    Returns:
        提取的文本内容
    """
    try:
        from PyPDF2 import PdfReader
        
        reader = PdfReader(io.BytesIO(file_content))
        pages_text = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                pages_text.append(text)
        
        return "\n\n".join(pages_text)
    except ImportError:
        return "[无法读取 PDF 文档：缺少 PyPDF2 库]"
    except Exception as e:
        return f"[读取 PDF 文档失败：{str(e)}]"


def extract_text_from_txt(file_content: bytes) -> str:
    """
    从纯文本文件提取内容
    
    Args:
        file_content: 文件二进制内容
        
    Returns:
        文本内容
    """
    # 尝试多种编码
    encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
    
    for encoding in encodings:
        try:
            return file_content.decode(encoding)
        except UnicodeDecodeError:
            continue
    
    return "[无法解码文本文件：未知编码]"


def extract_text_from_file(
    file_content: bytes,
    filename: str,
) -> Optional[str]:
    """
    根据文件类型提取文本
    
    Args:
        file_content: 文件二进制内容
        filename: 文件名（用于判断类型）
        
    Returns:
        提取的文本内容，如果不支持则返回 None
    """
    filename_lower = filename.lower()
    
    if filename_lower.endswith('.docx'):
        return extract_text_from_docx(file_content)
    elif filename_lower.endswith('.pdf'):
        return extract_text_from_pdf(file_content)
    elif filename_lower.endswith('.txt'):
        return extract_text_from_txt(file_content)
    elif filename_lower.endswith('.doc'):
        return "[暂不支持旧版 .doc 格式，请转换为 .docx]"
    else:
        return None


def get_supported_extensions() -> list[str]:
    """获取支持的文件扩展名列表"""
    return ['.docx', '.pdf', '.txt']
