"""
方案二：消息注入策略
通过附加新的 user 消息实现 skill 注入，支持清除和切换
"""
from typing import List, Dict, Any
import re

from .models import Skill


# Skill 注入标记
SKILL_START_TAG = "[SKILL_INJECTION:"
SKILL_END_TAG = "[/SKILL_INJECTION]"


class MessageInjectionStrategy:
    """消息注入策略"""
    
    @staticmethod
    def apply_skill(messages: List[Dict[str, Any]], skill: Skill) -> List[Dict[str, Any]]:
        """
        应用 skill：在消息末尾注入 skill 内容
        
        Args:
            messages: 消息列表
            skill: 要应用的 skill
            
        Returns:
            修改后的消息列表（包含注入的 skill 消息）
        """
        result = messages.copy()
        
        # 构建 skill 注入消息
        skill_message = {
            "role": "user",
            "content": f"""{SKILL_START_TAG}{skill.name}]
<command-message>The "{skill.name}" skill is loading</command-message>

{skill.content}

{SKILL_END_TAG}"""
        }
        
        result.append(skill_message)
        return result
    
    @staticmethod
    def clear_skill(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        清除 skill：移除所有带标记的 skill 注入消息
        
        Args:
            messages: 消息列表
            
        Returns:
            清除 skill 后的消息列表
        """
        result = []
        for msg in messages:
            content = msg.get("content", "")
            # 检查是否是 skill 注入消息
            if isinstance(content, str) and SKILL_START_TAG in content and SKILL_END_TAG in content:
                # 跳过这条消息
                continue
            result.append(msg)
        return result
    
    @staticmethod
    def switch_skill(messages: List[Dict[str, Any]], new_skill: Skill) -> List[Dict[str, Any]]:
        """
        切换 skill：先清除旧的，再注入新的
        
        Args:
            messages: 消息列表
            new_skill: 新的 skill
            
        Returns:
            修改后的消息列表
        """
        cleared = MessageInjectionStrategy.clear_skill(messages)
        return MessageInjectionStrategy.apply_skill(cleared, new_skill)
    
    @staticmethod
    def get_active_skill(messages: List[Dict[str, Any]]) -> str | None:
        """
        获取当前激活的 skill 名称
        
        Args:
            messages: 消息列表
            
        Returns:
            激活的 skill 名称，如果没有则返回 None
        """
        for msg in reversed(messages):
            content = msg.get("content", "")
            if isinstance(content, str) and SKILL_START_TAG in content:
                # 提取 skill 名称
                match = re.search(rf"\{SKILL_START_TAG}([^\]]+)\]", content)
                if match:
                    return match.group(1)
        return None
    
    @staticmethod
    def has_skill(messages: List[Dict[str, Any]]) -> bool:
        """检查消息中是否已有 skill 注入"""
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str) and SKILL_START_TAG in content:
                return True
        return False
