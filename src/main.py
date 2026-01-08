"""
Skill API 主服务 - FastAPI 实现 OpenAI 格式接口
"""
import json
import time
import uuid
from typing import List, Dict, Any, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from .config import config
from .models import ChatCompletionRequest, Message
from .skill_loader import skill_loader
from .openai_client import openai_client
from .strategy_system import SystemPromptStrategy
from .strategy_message import MessageInjectionStrategy


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时加载 skills
    skills = skill_loader.load_all()
    print(f"Loaded {len(skills)} skills: {list(skills.keys())}")
    yield
    # 关闭时清理
    await openai_client.close()


app = FastAPI(
    title="Skill API",
    description="OpenAI 格式 API 服务，支持 Skill 元工具",
    version="1.0.0",
    lifespan=lifespan
)


def get_strategy(strategy_name: Optional[str] = None):
    """获取注入策略"""
    strategy = strategy_name or config.SKILL_STRATEGY
    if strategy == "system":
        return SystemPromptStrategy
    return MessageInjectionStrategy


def messages_to_dict(messages: List[Message]) -> List[Dict[str, Any]]:
    """将 Message 对象列表转换为字典列表"""
    result = []
    for msg in messages:
        d = {"role": msg.role}
        if msg.content is not None:
            d["content"] = msg.content
        if msg.name:
            d["name"] = msg.name
        if msg.tool_calls:
            d["tool_calls"] = msg.tool_calls
        if msg.tool_call_id:
            d["tool_call_id"] = msg.tool_call_id
        result.append(d)
    return result


async def handle_skill_tool_call(
    tool_call: Dict[str, Any],
    messages: List[Dict[str, Any]],
    strategy_cls
) -> tuple[List[Dict[str, Any]], str]:
    """
    处理 Skill 工具调用
    
    Returns:
        (修改后的消息列表, skill 名称)
    """
    # 解析工具调用参数
    func = tool_call.get("function", {})
    args_str = func.get("arguments", "{}")
    try:
        args = json.loads(args_str)
    except json.JSONDecodeError:
        args = {}
    
    skill_name = args.get("command", "").strip()
    
    # 获取 skill
    skill = skill_loader.get_skill(skill_name)
    if not skill:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown skill: {skill_name}"
        )
    
    # 应用 skill
    modified_messages = strategy_cls.apply_skill(messages, skill)
    
    return modified_messages, skill_name


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    """
    聊天完成接口 - OpenAI 格式
    
    支持 Skill 元工具：
    1. 自动注入 Skill 工具定义
    2. 处理 LLM 的 Skill 工具调用
    3. 注入 skill 内容后继续对话
    """
    messages = messages_to_dict(request.messages)
    strategy_cls = get_strategy(request.strategy)
    
    # 准备工具列表
    tools = []
    if request.tools:
        tools = [t.model_dump() for t in request.tools]
    
    # 注入 Skill 工具
    if request.include_skill_tool:
        skill_tool = skill_loader.build_skill_tool_definition()
        tools.append(skill_tool)
    
    # 第一次调用 LLM
    response = await openai_client.chat_completion(
        messages=messages,
        model=request.model,
        tools=tools if tools else None,
        tool_choice=request.tool_choice,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
    )
    
    # 检查是否有 Skill 工具调用
    choices = response.get("choices", [])
    if not choices:
        return JSONResponse(content=response)
    
    assistant_message = choices[0].get("message", {})
    tool_calls = assistant_message.get("tool_calls", [])
    
    # 查找 Skill 工具调用
    skill_tool_call = None
    for tc in tool_calls:
        if tc.get("function", {}).get("name") == "Skill":
            skill_tool_call = tc
            break
    
    # 如果没有 Skill 调用，直接返回
    if not skill_tool_call:
        return JSONResponse(content=response)
    
    # 处理 Skill 工具调用
    modified_messages, skill_name = await handle_skill_tool_call(
        skill_tool_call, messages, strategy_cls
    )
    
    # 添加 assistant 的工具调用消息
    modified_messages.append({
        "role": "assistant",
        "content": None,
        "tool_calls": [skill_tool_call]
    })
    
    # 添加工具调用结果
    modified_messages.append({
        "role": "tool",
        "tool_call_id": skill_tool_call["id"],
        "content": f'<command-message>The "{skill_name}" skill is loading</command-message>'
    })
    
    # 第二次调用 LLM（带 skill 上下文）
    final_response = await openai_client.chat_completion(
        messages=modified_messages,
        model=request.model,
        tools=tools if tools else None,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
    )
    
    return JSONResponse(content=final_response)


@app.get("/v1/skills/list")
async def list_skills():
    """列出所有可用的 skills"""
    skills = skill_loader.get_all_skills()
    return {
        "skills": [
            {
                "name": s.name,
                "description": s.description,
                "file_path": s.file_path
            }
            for s in skills.values()
        ]
    }


@app.post("/v1/skills/clear")
async def clear_skill(request: ChatCompletionRequest):
    """
    清除消息中的 skill 注入（仅方案二有效）
    
    Returns:
        清除 skill 后的消息列表
    """
    messages = messages_to_dict(request.messages)
    strategy_cls = get_strategy(request.strategy)
    
    if hasattr(strategy_cls, "clear_skill"):
        cleared = strategy_cls.clear_skill(messages)
        return {"messages": cleared}
    
    return {"messages": messages}


@app.get("/v1/skills/reload")
async def reload_skills():
    """重新加载所有 skills"""
    skills = skill_loader.reload()
    return {
        "message": f"Reloaded {len(skills)} skills",
        "skills": list(skills.keys())
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
