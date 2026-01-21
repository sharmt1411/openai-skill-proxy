"""
方案一：系统提示词替换策略
在 system 消息中使用占位符 {{SKILL}} 并替换为 skill 内容
"""
import re
from typing import List, Dict, Any, Optional

from .models import Skill
from .skill_loader import skill_loader


SKILL_PLACEHOLDER = "{{SKILL}}"
# 用于包裹替换后的 Skill 内容，支持后续识别和再次替换
SKILL_CONTENT_START = "[SKILL_CONTENT]"
SKILL_CONTENT_END = "[/SKILL_CONTENT]"


class SystemPromptStrategy:
    """系统提示词替换策略"""
    
    @staticmethod
    def _filter_skill_tool_calls(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        过滤掉消息历史中之前的 Skill 工具调用记录
        
        识别并移除：
        - role=assistant 且 tool_calls 中只包含 Skill 调用的消息
        - 对应的 role=tool 消息（通过 tool_call_id 关联）
        
        Args:
            messages: 消息列表
            
        Returns:
            过滤后的消息列表
        """
        # 1. 先收集所有需要移除的 Skill tool_call_id
        skill_tool_call_ids = set()
        
        for msg in messages:
            if msg.get("role") == "assistant":
                tool_calls = msg.get("tool_calls", [])
                for tc in tool_calls:
                    if tc.get("function", {}).get("name") == "Skill":
                        skill_tool_call_ids.add(tc.get("id"))
        
        # 2. 过滤消息
        result = []
        for msg in messages:
            role = msg.get("role")
            
            # 检查是否是 Skill 相关的 tool 消息
            if role == "tool":
                tool_call_id = msg.get("tool_call_id")
                if tool_call_id in skill_tool_call_ids:
                    # 跳过这条 Skill 工具结果消息
                    continue
            
            # 检查是否是只包含 Skill 调用的 assistant 消息
            if role == "assistant":
                tool_calls = msg.get("tool_calls", [])
                if tool_calls:
                    # 过滤掉 Skill 调用
                    non_skill_calls = [
                        tc for tc in tool_calls 
                        if tc.get("function", {}).get("name") != "Skill"
                    ]
                    
                    if len(non_skill_calls) == 0:
                        # 如果全是 Skill 调用，跳过整个 assistant 消息
                        continue
                    elif len(non_skill_calls) < len(tool_calls):
                        # 如果有部分是 Skill 调用，只保留非 Skill 调用
                        new_msg = msg.copy()
                        new_msg["tool_calls"] = non_skill_calls
                        result.append(new_msg)
                        continue
            
            result.append(msg)
        
        return result
    
    @staticmethod
    def _restore_placeholder(content: str) -> str:
        """
        将已替换的 Skill 内容还原为占位符
        
        用于支持多轮对话中的技能切换：
        [SKILL_CONTENT]旧内容[/SKILL_CONTENT] -> {{SKILL}}
        
        Args:
            content: system 消息内容
            
        Returns:
            还原后的内容
        """
        # 使用正则匹配并替换 [SKILL_CONTENT]...[/SKILL_CONTENT] 为 {{SKILL}}
        pattern = re.escape(SKILL_CONTENT_START) + r".*?" + re.escape(SKILL_CONTENT_END)
        return re.sub(pattern, SKILL_PLACEHOLDER, content, flags=re.DOTALL)
    
    @staticmethod
    def apply_skill(
        messages: List[Dict[str, Any]], 
        skill: Skill,
        tool_call: Dict[str, Any] = None
    ) -> List[Dict[str, Any]]:
        """
        应用 skill：替换 system 消息中的占位符，并添加 tool_call 链
        
        消息流程:
        1. 清除历史中之前的 Skill 调用记录（避免模型误判）
        2. 还原之前的 Skill 内容为占位符（支持技能切换）
        3. 替换 system 消息中的 {{SKILL}} 为新的 skill 内容（用标记包裹）
        4. 添加 assistant 的 tool_calls 消息
        5. 添加 tool result 告知"已替换系统提示词"
        
        Args:
            messages: 消息列表
            skill: 要应用的 skill
            tool_call: LLM 返回的工具调用信息
            
        Returns:
            修改后的消息列表
        """
        # 1. 先清除之前的 Skill 调用记录
        filtered_messages = SystemPromptStrategy._filter_skill_tool_calls(messages)
        
        result = []
        
        # 2. 替换系统提示词中的占位符
        for msg in filtered_messages:
            new_msg = msg.copy()
            if msg.get("role") == "system":
                content = msg.get("content", "")
                
                # 2a. 先还原之前的 Skill 内容为占位符
                content = SystemPromptStrategy._restore_placeholder(content)
                
                # 2b. 如果有占位符，用标记包裹的新内容替换
                if SKILL_PLACEHOLDER in content:
                    wrapped_content = f"{SKILL_CONTENT_START}{skill.content}{SKILL_CONTENT_END}"
                    content = content.replace(SKILL_PLACEHOLDER, wrapped_content)
                
                new_msg["content"] = content
            result.append(new_msg)
        
        # 3. 添加 assistant 的 tool_calls 消息
        if tool_call:
            result.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [tool_call]
            })
            
            # 4. 添加 tool result
            result.append({
                "role": "tool",
                "tool_call_id": tool_call["id"],
                "content": f'<command-message>The "{skill.name}" skill has been loaded into system prompt.</command-message>'
            })
        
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
    
    @staticmethod
    def restore_from_marker(
        messages: List[Dict[str, Any]], 
        skill_name: str
    ) -> List[Dict[str, Any]]:
        """
        根据标记名称恢复 Skill 上下文（预加载）
        
        恢复完整的 tool_call 链结构：
        1. 替换 system prompt 中的 {{SKILL}} 占位符
        2. 在首次包含 marker 的 assistant 消息之前插入 tool_call 链
        
        Args:
            messages: 消息列表
            skill_name: 从标记中提取的技能名称
            
        Returns:
            注入 Skill 后的消息列表
        """
        import uuid
        import json
        
        # 获取 skill
        skill = skill_loader.get_skill(skill_name)
        if not skill:
            return messages
        
        # 1. 先清除之前的 Skill 调用记录
        filtered_messages = SystemPromptStrategy._filter_skill_tool_calls(messages)
        
        # 2. 替换系统提示词中的占位符
        result = []
        for msg in filtered_messages:
            new_msg = msg.copy()
            if msg.get("role") == "system":
                content = msg.get("content", "")
                
                # 2a. 先还原之前的 Skill 内容为占位符
                content = SystemPromptStrategy._restore_placeholder(content)
                
                # 2b. 如果有占位符，用标记包裹的新内容替换
                if SKILL_PLACEHOLDER in content:
                    wrapped_content = f"{SKILL_CONTENT_START}{skill.content}{SKILL_CONTENT_END}"
                    content = content.replace(SKILL_PLACEHOLDER, wrapped_content)
                
                new_msg["content"] = content
            result.append(new_msg)
        
        # 3. 找到首次包含 marker 的 assistant 消息位置
        marker_assistant_idx = -1
        for i, msg in enumerate(result):
            if msg.get("role") == "assistant":
                content = msg.get("content", "")
                if isinstance(content, str) and "<!-- @skill:" in content:
                    marker_assistant_idx = i
                    break
        
        # 4. 生成随机 tool_call_id
        tool_call_id = f"call_{uuid.uuid4().hex[:24]}"
        
        # 5. 构建 tool_call 链（不包含 skill 内容，因为已在 system prompt 中）
        tool_call_messages = [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": tool_call_id,
                    "type": "function",
                    "function": {
                        "name": "Skill",
                        "arguments": json.dumps({"command": skill_name})
                    }
                }]
            },
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "content": f'<command-message>The "{skill_name}" skill has been loaded into system prompt.</command-message>'
            }
        ]
        
        if marker_assistant_idx >= 0:
            # 在首次包含 marker 的 assistant 消息之前插入 tool_call 链
            for i, msg in enumerate(tool_call_messages):
                result.insert(marker_assistant_idx + i, msg)
        else:
            # 没有找到带 marker 的 assistant，在最后一个 user 消息之前插入
            last_user_idx = -1
            for i in range(len(result) - 1, -1, -1):
                if result[i].get("role") == "user":
                    last_user_idx = i
                    break
            
            if last_user_idx >= 0:
                for i, msg in enumerate(tool_call_messages):
                    result.insert(last_user_idx + i, msg)
            else:
                result.extend(tool_call_messages)
        
        return result
