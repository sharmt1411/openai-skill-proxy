"""
方案二：消息注入策略
通过附加新的 user 消息实现 skill 注入，支持清除和切换
"""
from typing import List, Dict, Any
import re

from .models import Skill
from .skill_loader import skill_loader


# Skill 注入标记
SKILL_START_TAG = "[SKILL_INJECTION:"
SKILL_END_TAG = "[/SKILL_INJECTION]"


class MessageInjectionStrategy:
    """消息注入策略"""
    
    @staticmethod
    def apply_skill(
        messages: List[Dict[str, Any]], 
        skill: Skill,
        tool_call: Dict[str, Any] = None
    ) -> List[Dict[str, Any]]:
        """
        应用 skill：添加 tool_call 链，然后附加 skill 内容作为 user 消息
        
        消息流程:
        1. 清除之前的 Skill 调用记录（只保留一轮）
        2. 添加 assistant 的 tool_calls 消息
        3. 添加 tool result 告知"技能已加载"
        4. 附加 user 消息（包含 skill 内容）
        
        Args:
            messages: 消息列表
            skill: 要应用的 skill
            tool_call: LLM 返回的工具调用信息
            
        Returns:
            修改后的消息列表（包含注入的 skill 消息）
        """
        # 1. 先清除之前的 Skill 调用记录
        result = MessageInjectionStrategy._filter_skill_messages(messages)
        
        # 2. 添加 assistant 的 tool_calls 消息
        if tool_call:
            result.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [tool_call]
            })
            
            # 3. 添加 tool result
            result.append({
                "role": "tool",
                "tool_call_id": tool_call["id"],
                "content": f'<command-message>The "{skill.name}" skill is loading</command-message>'
            })
        
        # 4. 构建并附加 skill 注入消息
        skill_message = {
            "role": "user",
            "content": f"""{SKILL_START_TAG}{skill.name}]

{skill.content}

{SKILL_END_TAG}

请根据上述技能知识库的内容回答用户的问题。"""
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
    def _filter_skill_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        过滤掉消息历史中之前的 Skill 调用记录（保证只保留一轮）
        
        识别并移除（这部分在marker版本中，如果调用者不使用返回的_skill_context，则不需要这部分）：
        - role=assistant 且 tool_calls 中只包含 Skill 调用的消息
        - 对应的 role=tool 消息（通过 tool_call_id 关联）
        - Skill 注入的 user 消息（包含 SKILL_START_TAG）
        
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
            content = msg.get("content", "")
            
            # 检查是否是 Skill 注入的 user 消息
            if role == "user" and isinstance(content, str):
                if SKILL_START_TAG in content and SKILL_END_TAG in content:
                    continue  # 跳过 Skill 注入消息
            
            # 检查是否是 Skill 相关的 tool 消息
            if role == "tool":
                tool_call_id = msg.get("tool_call_id")
                if tool_call_id in skill_tool_call_ids:
                    continue  # 跳过这条 Skill 工具结果消息
            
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
    
    @staticmethod
    def restore_from_marker(
        messages: List[Dict[str, Any]], 
        skill_name: str
    ) -> List[Dict[str, Any]]:
        """
        根据标记名称恢复 Skill 上下文（预加载）
        
        恢复完整的 tool_call 链结构：
        1. 找到首次包含 Skill marker 的 assistant 消息
        2. 在该消息之前插入：assistant(tool_calls) + tool(result) + user(skill_content)
        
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
        
        # 先清理之前的 Skill 注入（如果有）
        filtered_messages = MessageInjectionStrategy._filter_skill_messages(messages)
        
        # 找到首次包含 marker 的 assistant 消息位置
        marker_assistant_idx = -1
        for i, msg in enumerate(filtered_messages):
            if msg.get("role") == "assistant":
                content = msg.get("content", "")
                if isinstance(content, str) and "<!-- @skill:" in content:
                    marker_assistant_idx = i
                    break  # 找到首次就停止
        
        # 生成随机 tool_call_id
        tool_call_id = f"call_{uuid.uuid4().hex[:24]}"
        
        # 构建完整的 tool_call 链
        tool_call_messages = [
            # 1. assistant 的 tool_calls 消息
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
            # 2. tool result 消息
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "content": f'<command-message>The "{skill_name}" skill is loading</command-message>'
            },
            # 3. user 消息（skill 内容）
            {
                "role": "user",
                "content": f"""{SKILL_START_TAG}{skill.name}]

{skill.content}

{SKILL_END_TAG}

请根据上述技能知识库的内容回答用户的问题。"""
            }
        ]
        
        result = filtered_messages.copy()
        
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

