"""
Skill 标记模块 - 用于在 assistant 回复中嵌入/提取 Skill 标记

标记格式: <!-- @skill:技能名称 -->

用途:
- 客户端无感的 Skill 上下文传递
- 服务端根据标记自动预加载 Skill
"""
import re
from typing import List, Dict, Any, Optional


# 标记格式定义
SKILL_MARKER_PREFIX = "<!-- @skill:"
SKILL_MARKER_SUFFIX = " -->"
SKILL_MARKER_PATTERN = re.compile(r"<!-- @skill:([^>]+) -->")


def extract_skill_marker(messages: List[Dict[str, Any]]) -> Optional[str]:
    """
    从 messages 中提取最近的 Skill 标记
    
    扫描所有 assistant 消息的 content，返回最后一个标记的技能名称
    
    Args:
        messages: 消息列表
        
    Returns:
        技能名称，如果没有标记则返回 None
    """
    last_skill = None
    
    for msg in messages:
        if msg.get("role") == "assistant":
            content = msg.get("content", "")
            if isinstance(content, str):
                match = SKILL_MARKER_PATTERN.search(content)
                if match:
                    last_skill = match.group(1).strip()
    
    return last_skill


def append_skill_marker(content: str, skill_name: str) -> str:
    """
    在内容末尾附加 Skill 标记
    
    如果已有标记则替换为新标记
    
    Args:
        content: 原始内容
        skill_name: 技能名称
        
    Returns:
        附加标记后的内容
    """
    if not content:
        content = ""
    
    # 先移除已有的标记
    content = remove_skill_marker(content)
    
    # 附加新标记（换行后附加，保持格式）
    marker = f"{SKILL_MARKER_PREFIX}{skill_name}{SKILL_MARKER_SUFFIX}"
    
    # 如果内容末尾没有换行，添加一个
    if content and not content.endswith("\n"):
        content += "\n"
    
    return content + marker


def remove_skill_marker(content: str) -> str:
    """
    移除内容中的 Skill 标记
    
    Args:
        content: 原始内容
        
    Returns:
        移除标记后的内容
    """
    if not content:
        return content
    
    # 移除标记及其前面可能的换行符
    result = SKILL_MARKER_PATTERN.sub("", content)
    
    # 清理末尾多余的换行
    return result.rstrip("\n") + ("\n" if content.endswith("\n") else "")


def has_skill_marker(content: str) -> bool:
    """
    检查内容中是否有 Skill 标记
    
    Args:
        content: 内容字符串
        
    Returns:
        是否有标记
    """
    if not content:
        return False
    return bool(SKILL_MARKER_PATTERN.search(content))


def strip_markers_from_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    从 messages 中移除所有 assistant 消息的 Skill 标记
    
    用于在请求 LLM 之前清理标记，避免影响模型回复。
    标记只用于前端传递，不应该发送给 LLM。
    
    Args:
        messages: 消息列表
        
    Returns:
        移除标记后的消息列表（新列表，不修改原始数据）
    """
    result = []
    for msg in messages:
        if msg.get("role") == "assistant":
            content = msg.get("content", "")
            if isinstance(content, str) and has_skill_marker(content):
                # 移除标记
                new_msg = msg.copy()
                new_msg["content"] = remove_skill_marker(content)
                result.append(new_msg)
            else:
                result.append(msg)
        else:
            result.append(msg)
    return result

