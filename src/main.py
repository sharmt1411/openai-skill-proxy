"""
Skill API 主服务 - FastAPI 实现 OpenAI 格式接口
"""
import json
import logging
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

# 配置日志
logger = logging.getLogger(__name__)

# 创建日志格式
log_format = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# 控制台处理器
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)
console_handler.setFormatter(log_format)

# 文件处理器 - 保存到 logs 目录
import os
log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, "api_debug.log")

# 自定义文件处理器：每次写入后立即刷新
class FlushingFileHandler(logging.FileHandler):
    def emit(self, record):
        super().emit(record)
        self.flush()

file_handler = FlushingFileHandler(log_file, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(log_format)

# 配置根日志器
logging.basicConfig(
    level=logging.DEBUG,
    handlers=[console_handler, file_handler]
)

# 降低第三方库的日志级别，只显示警告及以上
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("uvicorn").setLevel(logging.INFO)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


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
    
    消息流程:
    - 系统提示词模式: 替换 {{SKILL}} + 添加 tool_calls 链
    - 消息注入模式: 添加 tool_calls 链 + 附加 user 消息(skill内容)
    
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
    
    # 应用策略处理 skill 内容
    # 策略会返回：
    #   - system 模式: 替换了 {{SKILL}} 的消息列表
    #   - message 模式: 原消息列表（skill 内容稍后单独附加）
    modified_messages = strategy_cls.apply_skill(messages, skill, tool_call)
    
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
    logger.info("="*60)
    logger.info("收到 /v1/chat/completions 请求")
    logger.debug(f"请求参数: model={request.model}, strategy={request.strategy}, "
                 f"include_skill_tool={request.include_skill_tool}, "
                 f"temperature={request.temperature}, max_tokens={request.max_tokens}")
    
    messages = messages_to_dict(request.messages)
    logger.debug(f"消息数量: {len(messages)}")
    for i, msg in enumerate(messages):
        role = msg.get('role', 'unknown')
        content_preview = str(msg.get('content', ''))[:100]
        logger.debug(f"  消息[{i}]: role={role}, content预览={content_preview}...")
    
    strategy_cls = get_strategy(request.strategy)
    logger.info(f"使用策略: {strategy_cls.__name__}")
    
    # 准备工具列表
    tools = []
    if request.tools:
        tools = [t.model_dump() for t in request.tools]
        logger.debug(f"用户提供的工具数量: {len(tools)}")
    
    # 注入 Skill 工具
    if request.include_skill_tool:
        skill_tool = skill_loader.build_skill_tool_definition()
        tools.append(skill_tool)
        logger.info("已注入 Skill 元工具")
    
    tool_names = [t.get('function', {}).get('name', 'unknown') for t in tools] if tools else []
    logger.debug(f"最终工具列表: {tool_names}")
    
    # 第一次调用 LLM
    logger.info(">>> 开始第一次 LLM 调用...")
    response = await openai_client.chat_completion(
        messages=messages,
        model=request.model,
        tools=tools if tools else None,
        tool_choice=request.tool_choice,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        thinking=request.thinking,
    )
    logger.info("<<< 第一次 LLM 调用完成")
    
    # 检查是否有 Skill 工具调用
    choices = response.get("choices", [])
    logger.debug(f"响应中 choices 数量: {len(choices)}")
    
    if not choices:
        logger.warning("响应中没有 choices，直接返回")
        return JSONResponse(content=response)
    
    assistant_message = choices[0].get("message", {})
    tool_calls = assistant_message.get("tool_calls", [])
    logger.debug(f"助手消息中 tool_calls 数量: {len(tool_calls)}")
    
    if tool_calls:
        for i, tc in enumerate(tool_calls):
            func_name = tc.get('function', {}).get('name', 'unknown')
            func_args = tc.get('function', {}).get('arguments', '{}')
            logger.debug(f"  tool_call[{i}]: name={func_name}, args={func_args}")
    
    # 查找 Skill 工具调用
    skill_tool_call = None
    for tc in tool_calls:
        if tc.get("function", {}).get("name") == "Skill":
            skill_tool_call = tc
            break
    
    # 如果没有 Skill 调用，直接返回
    if not skill_tool_call:
        logger.info("未检测到 Skill 工具调用，直接返回第一次响应")
        assistant_content = assistant_message.get('content', '')[:200]
        logger.debug(f"助手回复预览: {assistant_content}...")
        return JSONResponse(content=response)
    
    logger.info(f"检测到 Skill 工具调用: {skill_tool_call}")
    
    # 处理 Skill 工具调用（策略会自动添加 tool_call 消息链）
    logger.info(">>> 开始处理 Skill 工具调用...")
    modified_messages, skill_name = await handle_skill_tool_call(
        skill_tool_call, messages, strategy_cls
    )
    logger.info(f"<<< Skill 处理完成，使用的 skill: {skill_name}")
    logger.debug(f"修改后消息数量: {len(modified_messages)}")
    for i, msg in enumerate(modified_messages):
        role = msg.get('role', 'unknown')
        content_preview = str(msg.get('content', ''))[:100]
        logger.debug(f"  >>修改后消息[{i}]: role={role}, content预览={content_preview}...")
    
    # 第二次调用 LLM（带 skill 上下文）
    logger.info(">>> 开始第二次 LLM 调用（带 skill 上下文）...")
    final_response = await openai_client.chat_completion(
        messages=modified_messages,
        model=request.model,
        tools=tools if tools else None,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        thinking=request.thinking,
    )
    logger.info("<<< 第二次 LLM 调用完成")
    
    # 记录最终响应信息
    final_choices = final_response.get("choices", [])
    if final_choices:
        final_content = final_choices[0].get('message', {}).get('content', '')[:200]
        logger.debug(f"最终回复预览: {final_content}...")
    
    logger.info("请求处理完成")
    logger.info("="*60)
    
    # 构建增强响应：包含修改后的消息列表，让客户端可以维持完整上下文
    # 将 assistant 的最终回复也添加到消息列表中
    final_assistant_message = final_choices[0].get("message", {}) if final_choices else {}
    complete_messages = modified_messages.copy()
    complete_messages.append({
        "role": "assistant",
        "content": final_assistant_message.get("content", "")
    })
    
    # 在响应中添加额外字段
    enhanced_response = final_response.copy()
    enhanced_response["_skill_context"] = {
        "skill_used": skill_name,
        "messages": complete_messages  # 包含完整消息链，客户端应用此更新消息历史
    }
    
    logger.debug(f"返回增强响应，包含 {len(complete_messages)} 条消息供客户端更新")
    
    return JSONResponse(content=enhanced_response)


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
