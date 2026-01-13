"""
知识库加载器

负责加载和管理静态知识库内容
"""

from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
import hashlib


@dataclass
class KnowledgeDocument:
    """知识文档"""
    filename: str
    content: str
    category: str = ""  # 文档分类
    hash: str = ""  # 内容哈希，用于检测变更
    
    def __post_init__(self):
        if not self.hash:
            self.hash = hashlib.md5(self.content.encode()).hexdigest()[:8]


@dataclass
class KnowledgeBase:
    """知识库"""
    documents: list[KnowledgeDocument] = field(default_factory=list)
    
    @property
    def total_size(self) -> int:
        """总字符数"""
        return sum(len(doc.content) for doc in self.documents)
    
    def get_by_category(self, category: str) -> list[KnowledgeDocument]:
        """按分类获取文档"""
        return [doc for doc in self.documents if doc.category == category]
    
    def to_prompt_text(self) -> str:
        """转换为提示词格式的文本"""
        parts = []
        for doc in self.documents:
            parts.append(f"\n## {doc.filename}\n{doc.content}\n")
        return "".join(parts)


class KnowledgeLoader:
    """知识库加载器"""
    
    # 文件名前缀到分类的映射（2026-01 更新版）
    CATEGORY_MAPPING = {
        "01": "数据库查询",      # 01_Database_Internal_Query.md
        "02": "操作指南",        # 02_Platform_Operations_Guide.md
        "03": "耗材业务",        # 03_Consumables_Business_Guide.md
        "04": "药品业务",        # 04_Drugs_Business_Guide.md
        "05": "饮片业务",        # 05_TCM_Business_Guide.md
        "06": "采购流程",        # 06_General_Procurement_Flow.md
        "07": "接口基础",        # 07_Interface_Integration_Basics.md
        "08": "企业接口",        # 08_Enterprise_Interface_List.md
        "09": "医院接口",        # 09_Hospital_Interface_List.md
        "10": "后台结构",        # 10_Admin_Backend_Structure.md
        "11": "账号服务",        # 11_Service_Guide_Account_Access.md
        "12": "耗材服务",        # 12_Service_Guide_Consumables.md
        "13": "药品服务",        # 13_Service_Guide_Drugs.md
        "14": "接口验收",        # 14_Interface_Acceptance_Guide.md
        "15": "数据字典规则",    # 15_Data_Dictionary_Rules.md
        "16": "数据库表结构",    # 16_Database_Schema_Dictionary.md
    }
    
    def __init__(self, knowledge_dir: Path, learned_dir: Optional[Path] = None):
        self.knowledge_dir = knowledge_dir
        self.learned_dir = learned_dir
        self._cache: Optional[KnowledgeBase] = None
        self._learned_cache: list[str] = []
    
    def _detect_category(self, filename: str) -> str:
        """根据文件名检测分类"""
        prefix = filename[:2]
        return self.CATEGORY_MAPPING.get(prefix, "其他")
    
    def load(self, force_reload: bool = False) -> KnowledgeBase:
        """
        加载知识库
        
        Args:
            force_reload: 是否强制重新加载
            
        Returns:
            知识库对象
        """
        if self._cache and not force_reload:
            return self._cache
        
        documents = []
        
        if self.knowledge_dir.exists():
            for file_path in sorted(self.knowledge_dir.glob("*.md")):
                content = file_path.read_text(encoding="utf-8")
                category = self._detect_category(file_path.name)
                
                documents.append(KnowledgeDocument(
                    filename=file_path.name,
                    content=content,
                    category=category,
                ))
        
        self._cache = KnowledgeBase(documents=documents)
        return self._cache
    
    def load_learned_knowledge(self, force_reload: bool = False) -> list[str]:
        """
        加载学习到的经验知识
        
        Returns:
            经验知识列表
        """
        if self._learned_cache and not force_reload:
            return self._learned_cache
        
        self._learned_cache = []
        
        if self.learned_dir and self.learned_dir.exists():
            for file_path in sorted(self.learned_dir.glob("*.md")):
                content = file_path.read_text(encoding="utf-8")
                self._learned_cache.append(content)
        
        return self._learned_cache
    
    def get_relevant_documents(
        self,
        query: str,
        categories: Optional[list[str]] = None,
    ) -> list[KnowledgeDocument]:
        """
        获取与查询相关的文档（简单关键词匹配）
        
        Args:
            query: 查询文本
            categories: 限定的分类列表
            
        Returns:
            相关文档列表
        """
        kb = self.load()
        
        # 如果指定了分类，先过滤
        candidates = kb.documents
        if categories:
            candidates = [doc for doc in candidates if doc.category in categories]
        
        # 简单的关键词匹配（后续可以升级为向量检索）
        keywords = query.lower().split()
        scored = []
        
        for doc in candidates:
            content_lower = doc.content.lower()
            score = sum(1 for kw in keywords if kw in content_lower)
            if score > 0:
                scored.append((score, doc))
        
        # 按相关度排序
        scored.sort(key=lambda x: x[0], reverse=True)
        
        return [doc for _, doc in scored]
    
    def reload(self) -> None:
        """重新加载所有内容"""
        self._cache = None
        self._learned_cache = []
        self.load()
        self.load_learned_knowledge()
