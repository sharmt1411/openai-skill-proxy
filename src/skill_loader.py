"""
Skill 加载器 - 扫描 skills 目录并加载 skill 文件
"""
import os
from pathlib import Path
from typing import Dict, Optional
import frontmatter

from .models import Skill
from .config import config


class SkillLoader:
    """Skill 加载器"""
    
    def __init__(self, skills_dir: Optional[str] = None):
        self.skills_dir = Path(skills_dir or config.SKILLS_DIR)
        self._skills: Dict[str, Skill] = {}
        self._loaded = False
    
    def load_all(self) -> Dict[str, Skill]:
        """扫描并加载所有 skill 文件"""
        if self._loaded:
            return self._skills
        
        if not self.skills_dir.exists():
            self.skills_dir.mkdir(parents=True, exist_ok=True)
            return self._skills
        
        for md_file in self.skills_dir.glob("*.md"):
            try:
                skill = self._load_skill_file(md_file)
                if skill:
                    self._skills[skill.name] = skill
            except Exception as e:
                print(f"Warning: Failed to load skill from {md_file}: {e}")
        
        self._loaded = True
        return self._skills
    
    def _load_skill_file(self, file_path: Path) -> Optional[Skill]:
        """从单个 md 文件加载 skill"""
        with open(file_path, "r", encoding="utf-8") as f:
            post = frontmatter.load(f)
        
        name = post.metadata.get("name")
        description = post.metadata.get("description")
        
        if not name or not description:
            print(f"Warning: Skill file {file_path} missing name or description")
            return None
        
        return Skill(
            name=name,
            description=description,
            content=post.content,
            file_path=str(file_path)
        )
    
    def get_skill(self, name: str) -> Optional[Skill]:
        """获取指定 skill"""
        if not self._loaded:
            self.load_all()
        return self._skills.get(name)
    
    def get_all_skills(self) -> Dict[str, Skill]:
        """获取所有 skills"""
        if not self._loaded:
            self.load_all()
        return self._skills
    
    def build_skill_tool_definition(self) -> dict:
        """构建 Skill 工具的 OpenAI 格式定义"""
        skills = self.get_all_skills()
        
        # 动态生成 available_skills 列表
        if skills:
            skills_list = "\n".join(
                f'"{s.name}": {s.description}' for s in skills.values()
            )
        else:
            skills_list = "(No skills available)"
        
        description = f"""Execute a skill within the main conversation

<skills_instructions>
When users ask you to perform tasks, check if any of the available skills below can help complete the task more effectively. Skills provide specialized capabilities and domain knowledge.

How to use skills:
- Invoke skills using this tool with the skill name only
- When you invoke a skill, you will see <command-message>The "{{name}}" skill is loading</command-message>
- The skill's prompt will expand and provide detailed instructions on how to complete the task

Important:
- Only use skills listed in <available_skills> below
- Do not invoke a skill that is already running
</skills_instructions>

<available_skills>
{skills_list}
</available_skills>"""
        
        return {
            "type": "function",
            "function": {
                "name": "Skill",
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "要激活的技能名称"
                        }
                    },
                    "required": ["command"]
                }
            }
        }
    
    def reload(self):
        """重新加载所有 skills"""
        self._skills.clear()
        self._loaded = False
        return self.load_all()


# 全局实例
skill_loader = SkillLoader()
