"""
提示词引擎

负责加载和管理提示词模板，注入知识库内容和红线规则
"""

from pathlib import Path
from functools import lru_cache


class PromptEngine:
    """提示词管理引擎"""
    
    def __init__(
        self,
        prompt_file: Path,
        knowledge_base_dir: Path,
        learned_knowledge_dir: Path,
        redlines_file: Path | None = None,
        corrections_file: Path | None = None,
        redline_additions_file: Path | None = None,
        human_experience_file: Path | None = None,
    ):
        self.prompt_file = prompt_file
        self.knowledge_base_dir = knowledge_base_dir
        self.learned_knowledge_dir = learned_knowledge_dir
        self.redlines_file = redlines_file
        # 新增：独立的知识文件
        self.corrections_file = corrections_file
        self.redline_additions_file = redline_additions_file
        self.human_experience_file = human_experience_file
        
        # 缓存加载的内容
        self._base_prompt: str | None = None
        self._knowledge_cache: dict[str, str] = {}
        self._redlines: str | None = None
    
    def load_base_prompt(self) -> str:
        """加载基础提示词"""
        if self._base_prompt is None:
            if self.prompt_file.exists():
                self._base_prompt = self.prompt_file.read_text(encoding="utf-8")
            else:
                self._base_prompt = ""
        return self._base_prompt
    
    def load_knowledge_base(self) -> dict[str, str]:
        """
        加载知识库文件
        
        Returns:
            文件名到内容的映射
        """
        if not self._knowledge_cache:
            if self.knowledge_base_dir.exists():
                for file_path in self.knowledge_base_dir.glob("*.md"):
                    content = file_path.read_text(encoding="utf-8")
                    self._knowledge_cache[file_path.name] = content
        
        return self._knowledge_cache
    
    def load_learned_knowledge(self) -> list[str]:
        """
        加载学习到的经验知识
        
        Returns:
            经验知识列表
        """
        learned = []
        
        if self.learned_knowledge_dir.exists():
            for file_path in self.learned_knowledge_dir.glob("*.md"):
                content = file_path.read_text(encoding="utf-8")
                learned.append(content)
        
        return learned
    
    def load_redlines(self) -> str:
        """
        加载红线规则文件（包括核心规则、纠错和补充红线）
        
        红线规则定义了智能体必须遵守的边界和纠正规则
        """
        if self._redlines is None:
            parts = []
            
            # 1. 核心红线规则
            if self.redlines_file and self.redlines_file.exists():
                parts.append(self.redlines_file.read_text(encoding="utf-8"))
            
            # 2. 纠错记录
            if self.corrections_file and self.corrections_file.exists():
                content = self.corrections_file.read_text(encoding="utf-8")
                if content.strip():
                    parts.append("\n\n---\n# 纠错记录\n" + content)
            
            # 3. 红线补充
            if self.redline_additions_file and self.redline_additions_file.exists():
                content = self.redline_additions_file.read_text(encoding="utf-8")
                if content.strip():
                    parts.append("\n\n---\n# 红线补充\n" + content)
            
            # 4. 人工经验
            if self.human_experience_file and self.human_experience_file.exists():
                content = self.human_experience_file.read_text(encoding="utf-8")
                if content.strip():
                    parts.append("\n\n---\n# 人工经验\n" + content)
            
            self._redlines = "\n".join(parts)
        
        return self._redlines
    
    def build_system_prompt(self) -> str:
        """
        构建完整的系统提示词
        
        包含：
        1. 基础提示词（提示词.md）
        2. 红线规则（必须遵守的边界）
        3. 知识库内容
        4. 学习到的经验
        """
        parts = []
        
        # 1. 基础提示词
        base_prompt = self.load_base_prompt()
        if base_prompt:
            parts.append(base_prompt)
        
        # 2. 红线规则（优先级高，放在知识库前面）
        redlines = self.load_redlines()
        if redlines:
            parts.append("\n\n---\n# ⚠️ 红线规则（必须严格遵守）\n")
            parts.append(redlines)
        
        # 3. 知识库
        knowledge = self.load_knowledge_base()
        if knowledge:
            parts.append("\n\n---\n# 知识库文件\n")
            for filename, content in sorted(knowledge.items()):
                parts.append(f"\n## {filename}\n{content}\n")
        
        # 4. 学习到的经验
        learned = self.load_learned_knowledge()
        if learned:
            parts.append("\n\n---\n# 学习到的经验知识\n")
            parts.append("以下是从历史成功案例中总结的经验，可以作为解答问题的参考：\n")
            for i, exp in enumerate(learned, 1):
                parts.append(f"\n### 经验 {i}\n{exp}\n")
        
        return "".join(parts)
    
    def reload(self) -> None:
        """重新加载所有内容（清除缓存）"""
        self._base_prompt = None
        self._knowledge_cache.clear()
        self._redlines = None


@lru_cache
def get_prompt_engine(
    prompt_file: str,
    knowledge_base_dir: str,
    learned_knowledge_dir: str,
    redlines_file: str | None = None,
) -> PromptEngine:
    """获取提示词引擎单例"""
    return PromptEngine(
        prompt_file=Path(prompt_file),
        knowledge_base_dir=Path(knowledge_base_dir),
        learned_knowledge_dir=Path(learned_knowledge_dir),
        redlines_file=Path(redlines_file) if redlines_file else None,
    )
