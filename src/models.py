"""
Pydantic 数据模型 - OpenAI API 格式
"""
from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


class Message(BaseModel):
    """聊天消息"""
    role: Literal["system", "user", "assistant", "tool"]
    content: Optional[str] = None
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None


class FunctionDefinition(BaseModel):
    """函数定义"""
    name: str
    description: str
    parameters: Dict[str, Any]


class ToolDefinition(BaseModel):
    """工具定义"""
    type: Literal["function"] = "function"
    function: FunctionDefinition


class ChatCompletionRequest(BaseModel):
    """聊天完成请求"""
    model: Optional[str] = None
    messages: List[Message]
    tools: Optional[List[ToolDefinition]] = None
    tool_choice: Optional[Any] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    stream: Optional[bool] = False
    thinking: Optional[Dict[str, Any]] = None
    
    # 额外 OpenAI 兼容参数
    top_p: Optional[float] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None
    stop: Optional[Any] = None  # str 或 List[str]
    
    # 扩展字段
    strategy: Optional[Literal["system", "message"]] = None  # 注入策略
    include_skill_tool: Optional[bool] = True  # 是否注入 Skill 工具


class ToolCall(BaseModel):
    """工具调用"""
    id: str
    type: str = "function"
    function: Dict[str, Any]


class ChatCompletionChoice(BaseModel):
    """聊天完成选项"""
    index: int
    message: Message
    finish_reason: Optional[str] = None


class Usage(BaseModel):
    """Token 使用统计"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatCompletionResponse(BaseModel):
    """聊天完成响应"""
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[ChatCompletionChoice]
    usage: Optional[Usage] = None


class Skill(BaseModel):
    """Skill 技能定义"""
    name: str
    description: str
    content: str  # markdown 内容（不含 frontmatter）
    file_path: str  # 文件路径
