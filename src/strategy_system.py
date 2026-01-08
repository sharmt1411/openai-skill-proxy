"""
方案一：系统提示词替换策略
在 system 消息中使用占位符 {{SKILL}} 并替换为 skill 内容
"""
from typing import List, Dict, Any, Optional
import re

from .models import Message, Skill


SKILL_PLACEHOLDER = "{{SKILL}}"


class SystemPromptStrategy:
    """系统提示词替换策略"""
    
    @staticmethod
    def apply_skill(messages: List[Dict[str, Any]], skill: Skill) -> List[Dict[str, Any]]:
        """
        应用 skill：替换 system 消息中的占位符
        
        Args:
            messages: 消息列表
            skill: 要应用的 skill
            
        Returns:
            修改后的消息列表
        """
        result = []
        for msg in messages:
            new_msg = msg.copy()
            if msg.get("role") == "system" and SKILL_PLACEHOLDER in msg.get("content", ""):
                new_msg["content"] = msg["content"].replace(SKILL_PLACEHOLDER, skill.content)
            result.append(new_msg)
        return result
    
    @staticmethod
    def clear_skill(messages: List[Dict[str, Any]], original_system: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        清除 skill：将 system 消息恢复为原始状态
        
        注意：由于替换是单向的，需要提供原始 system 内容或使用占位符标记
        
        Args:
            messages: 消息列表
            original_system: 原始的 system 消息内容（可选）
            
        Returns:
            修改后的消息列表
        """
        if original_system is None:
            # 如果没有提供原始内容，无法恢复
            return messages
        
        result = []
        for msg in messages:
            new_msg = msg.copy()
            if msg.get("role") == "system":
                new_msg["content"] = original_system
            result.append(new_msg)
        return result
    
    @staticmethod
    def has_placeholder(messages: List[Dict[str, Any]]) -> bool:
        """检查消息中是否包含 skill 占位符"""
        for msg in messages:
            if msg.get("role") == "system" and SKILL_PLACEHOLDER in msg.get("content", ""):
                return True
        return False
