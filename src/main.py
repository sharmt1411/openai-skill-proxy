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
from fastapi.responses import JSONResponse, StreamingResponse

from .config import config
from .models import ChatCompletionRequest, Message
from .skill_loader import skill_loader
from .openai_client import openai_client
from .strategy_system import SystemPromptStrategy
from .strategy_message import MessageInjectionStrategy
from .skill_marker import extract_skill_marker, append_skill_marker, strip_markers_from_messages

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


def build_extra_params(request: ChatCompletionRequest) -> Dict[str, Any]:
    """构建额外请求参数，直接透传给上游 API"""
    params = {}
    if request.temperature is not None:
        params["temperature"] = request.temperature
    if request.max_tokens is not None:
        params["max_tokens"] = request.max_tokens
    if request.top_p is not None:
        params["top_p"] = request.top_p
    if request.frequency_penalty is not None:
        params["frequency_penalty"] = request.frequency_penalty
    if request.presence_penalty is not None:
        params["presence_penalty"] = request.presence_penalty
    if request.stop is not None:
        params["stop"] = request.stop
    if request.thinking is not None:
        params["thinking"] = request.thinking
    if request.tool_choice is not None:
        params["tool_choice"] = request.tool_choice
    return params


async def stream_chat_completions(request: ChatCompletionRequest):
    """
    流式处理聊天完成请求
    
    核心逻辑:
    1. 实时转发 content 和 reasoning_content
    2. 检测到 tool_calls 时判断首个工具名称:
       - 非 Skill: 后续所有 chunks 直接透传
       - 是 Skill: 累积参数，不转发，流结束后二次请求
    3. 二次请求的响应追加流式转发
    """
    logger.info("进入流式处理模式")
    
    messages = messages_to_dict(request.messages)
    strategy_cls = get_strategy(request.strategy)
    
    # 准备工具列表
    tools = []
    if request.tools:
        tools = [t.model_dump() for t in request.tools]
    if request.include_skill_tool:
        skill_tool = skill_loader.build_skill_tool_definition()
        tools.append(skill_tool)
    
    extra_params = build_extra_params(request)
    
    # ========== 新增：Skill 标记预加载 ==========
    preloaded_skill_name = extract_skill_marker(messages)
    if preloaded_skill_name:
        logger.info(f"[流式] 检测到 Skill 标记: {preloaded_skill_name}，进行预加载")
        if hasattr(strategy_cls, 'restore_from_marker'):
            messages = strategy_cls.restore_from_marker(messages, preloaded_skill_name)
            logger.debug(f"预加载后消息数量: {len(messages)}")
    # ========== 预加载结束 ==========
    
    # 状态变量
    accumulated_content = ""        # 累积的文本内容
    accumulated_reasoning = ""      # 累积的思考内容
    tool_calls_data = {}            # 累积的 tool_calls: {index: {id, name, arguments}}
    is_skill_call = None            # None=未确定, True=Skill, False=非Skill
    passthrough_mode = False        # 直接透传模式
    current_skill_name = preloaded_skill_name  # 当前激活的 Skill（预加载或新调用）
    
    # ========== 清理 marker：LLM 不应该看到这些标记 ==========
    messages = strip_markers_from_messages(messages)
    logger.debug("[流式] 已从 messages 中移除所有 Skill 标记")
    # ========== 清理结束 ==========
    
    logger.info(">>> 开始第一次流式 LLM 调用...")
    
    async for line in openai_client.chat_completion_stream(
        messages=messages,
        model=request.model,
        tools=tools if tools else None,
        **extra_params
    ):
        # 处理 SSE 行
        if not line.startswith("data: "):
            continue
        
        data_str = line[6:]  # 去掉 "data: " 前缀
        
        # 处理结束标记
        if data_str.strip() == "[DONE]":
            # Skill 模式不在这里发送 [DONE]，等二次请求完成后发送
            if is_skill_call is not True:
                yield line + "\n\n"
            break
        
        try:
            chunk = json.loads(data_str)
        except json.JSONDecodeError:
            continue
        
        choices = chunk.get("choices", [])
        if not choices:
            # 如果是最终的 usage 信息等，非 Skill 模式下透传
            if is_skill_call is not True:
                yield line + "\n\n"
            continue
        
        delta = choices[0].get("delta", {})
        
        # 处理 content
        content = delta.get("content", "")
        if content:
            accumulated_content += content
        
        # 处理 reasoning_content (思考内容)
        reasoning = delta.get("reasoning_content", "")
        if reasoning:
            accumulated_reasoning += reasoning
        
        # 处理 tool_calls
        tc_deltas = delta.get("tool_calls", [])
        for tc in tc_deltas:
            idx = tc.get("index", 0)
            
            if idx not in tool_calls_data:
                tool_calls_data[idx] = {"id": "", "name": "", "arguments": ""}
            
            if "id" in tc:
                tool_calls_data[idx]["id"] = tc["id"]
            
            func = tc.get("function", {})
            if "name" in func:
                tool_calls_data[idx]["name"] = func["name"]
                
                # 首次检测到工具名称，判断是否是 Skill
                if is_skill_call is None:
                    if func["name"] == "Skill":
                        is_skill_call = True
                        logger.info("检测到 Skill 工具调用，进入拦截模式")
                    else:
                        is_skill_call = False
                        passthrough_mode = True
                        logger.info(f"检测到非 Skill 工具: {func['name']}，进入透传模式")
            
            if "arguments" in func:
                tool_calls_data[idx]["arguments"] += func["arguments"]
        
        # 根据模式决定是否转发
        if passthrough_mode:
            # 非 Skill 工具调用，直接透传所有内容
            yield line + "\n\n"
        elif is_skill_call is True:
            # Skill 模式：只转发 content 和 reasoning_content
            if content or reasoning:
                # 构建只包含 content/reasoning 的 chunk 转发
                forward_delta = {"role": "assistant"}
                if content:
                    forward_delta["content"] = content
                if reasoning:
                    forward_delta["reasoning_content"] = reasoning
                
                forward_chunk = chunk.copy()
                forward_chunk["choices"] = [{"delta": forward_delta, "index": 0}]
                yield f"data: {json.dumps(forward_chunk, ensure_ascii=False)}\n\n"
        else:
            # 还未检测到 tool_calls，正常转发
            yield line + "\n\n"
    
    logger.info(f"第一次流式调用完成: content长度={len(accumulated_content)}, "
                f"reasoning长度={len(accumulated_reasoning)}, "
                f"tool_calls数量={len(tool_calls_data)}, is_skill={is_skill_call}")
    
    # 如果没有 Skill 调用，结束
    # 注意：预加载时不附加 marker（marker 只在首次 Skill 调用时附加）
    if is_skill_call is not True:
        logger.info("无 Skill 调用，流式结束")
        if current_skill_name:
            logger.info(f"[流式预加载模式] Skill '{current_skill_name}' 已在上下文中，不附加新标记")
        yield "data: [DONE]\n\n"
        return
    
    # 处理 Skill 调用：构建完整的 tool_call 并进行二次请求
    logger.info(">>> 开始处理 Skill 工具调用并发起二次请求...")
    
    # 构建 tool_call 对象
    skill_tool_call = None
    for idx, tc_data in tool_calls_data.items():
        if tc_data["name"] == "Skill":
            skill_tool_call = {
                "id": tc_data["id"],
                "type": "function",
                "function": {
                    "name": tc_data["name"],
                    "arguments": tc_data["arguments"]
                }
            }
            break
    
    if not skill_tool_call:
        logger.warning("未找到 Skill 工具调用数据")
        yield "data: [DONE]\n\n"
        return
    
    # 应用策略处理 skill
    try:
        modified_messages, skill_name = await handle_skill_tool_call(
            skill_tool_call, messages, strategy_cls
        )
        logger.info(f"Skill '{skill_name}' 已加载，发起二次流式请求")
    except HTTPException as e:
        logger.error(f"Skill 处理失败: {e.detail}")
        yield "data: [DONE]\n\n"
        return
    
    # 第二次流式调用（带 skill 上下文）
    logger.info(">>> 开始第二次流式 LLM 调用...")
    
    # 根据配置决定二次请求是否开启思考
    second_call_params = extra_params.copy()
    if not config.SKILL_SECOND_CALL_THINKING:
        # 关闭思考模式：使用 {"type": "disabled"}
        second_call_params["thinking"] = {"type": "disabled"}
        logger.info("二次请求已关闭思考模式 (SKILL_SECOND_CALL_THINKING=false)")
    
    # ========== 新增：在二次流式响应中附加 Skill 标记 ==========
    # 需要拦截 [DONE]，在其之前插入标记
    async for line in openai_client.chat_completion_stream(
        messages=modified_messages,
        model=request.model,
        tools=tools if tools else None,
        **second_call_params
    ):
        # 检测 [DONE] 标记
        if line.strip() == "data: [DONE]":
            # 在 [DONE] 之前插入 Skill 标记
            marker = f"\n<!-- @skill:{skill_name} -->"
            marker_chunk = {
                "id": f"skill-marker-{skill_name}",
                "object": "chat.completion.chunk",
                "choices": [{
                    "delta": {"content": marker},
                    "index": 0
                }]
            }
            yield f"data: {json.dumps(marker_chunk, ensure_ascii=False)}\n\n"
            logger.info(f"[流式] 已附加 Skill 标记: {skill_name}")
            # 然后发送 [DONE]
            yield line + "\n\n"
        else:
            yield line + "\n\n"
    # ========== 标记附加结束 ==========
    
    logger.info("流式处理完成")


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    """
    聊天完成接口 - OpenAI 格式
    
    支持 Skill 元工具：
    1. 自动注入 Skill 工具定义
    2. 处理 LLM 的 Skill 工具调用
    3. 注入 skill 内容后继续对话
    
    支持流式和非流式两种模式
    """
    logger.info("="*60)
    logger.info(f"收到 /v1/chat/completions 请求 (stream={request.stream})")
    logger.debug(f"请求参数: model={request.model}, strategy={request.strategy}, "
                 f"include_skill_tool={request.include_skill_tool}, "
                 f"temperature={request.temperature}, max_tokens={request.max_tokens}")
    
    # 流式模式
    if request.stream:
        return StreamingResponse(
            stream_chat_completions(request),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )
    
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
    
    # ========== 新增：Skill 标记预加载 ==========
    # 检查 messages 中是否有 Skill 标记，如有则预加载
    preloaded_skill_name = extract_skill_marker(messages)
    if preloaded_skill_name:
        logger.info(f"检测到 Skill 标记: {preloaded_skill_name}，进行预加载")
        # 根据策略预加载 Skill
        if hasattr(strategy_cls, 'restore_from_marker'):
            messages = strategy_cls.restore_from_marker(messages, preloaded_skill_name)
            logger.debug(f"预加载后消息数量: {len(messages)}")
    # ========== 预加载结束 ==========
    
    # ========== 清理 marker：LLM 不应该看到这些标记 ==========
    messages = strip_markers_from_messages(messages)
    logger.debug("已从 messages 中移除所有 Skill 标记")
    # ========== 清理结束 ==========
    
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
    # 注意：预加载时不再附加 marker（marker 只在首次 Skill 调用时附加）
    if not skill_tool_call:
        logger.info("未检测到 Skill 工具调用，直接返回第一次响应")
        if preloaded_skill_name:
            logger.info(f"[预加载模式] Skill '{preloaded_skill_name}' 已在上下文中，不附加新标记")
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
    
    # 根据配置决定二次请求是否开启思考
    if not config.SKILL_SECOND_CALL_THINKING:
        # 关闭思考模式：使用 {"type": "disabled"}
        second_call_thinking = {"type": "disabled"}
        logger.info("二次请求已关闭思考模式 (SKILL_SECOND_CALL_THINKING=false)")
    else:
        second_call_thinking = request.thinking
    
    final_response = await openai_client.chat_completion(
        messages=modified_messages,
        model=request.model,
        tools=tools if tools else None,
        temperature=request.temperature,
        max_tokens=request.max_tokens,
        thinking=second_call_thinking,
    )
    logger.info("<<< 第二次 LLM 调用完成")
    
    # 记录最终响应信息
    final_choices = final_response.get("choices", [])
    final_assistant_message = final_choices[0].get("message", {}) if final_choices else {}
    final_content = final_assistant_message.get('content', '') or ''
    
    if final_content:
        logger.debug(f"最终回复预览: {final_content[:200]}...")
    
    # ========== 新增：附加 Skill 标记 ==========
    # 在最终响应中附加当前使用的 Skill 标记
    if skill_name and final_content:
        final_content = append_skill_marker(final_content, skill_name)
        logger.info(f"已附加 Skill 标记: {skill_name}")
    # ========== 标记附加结束 ==========
    
    logger.info("请求处理完成")
    logger.info("="*60)
    
    # 构建增强响应：包含修改后的消息列表，让客户端可以维持完整上下文
    # 将 assistant 的最终回复也添加到消息列表中（包含标记）
    complete_messages = modified_messages.copy()
    complete_messages.append({
        "role": "assistant",
        "content": final_content
    })
    
    # 更新响应中的 content（附加标记后的）
    enhanced_response = final_response.copy()
    enhanced_response["choices"] = enhanced_response.get("choices", []).copy()
    if enhanced_response["choices"]:
        enhanced_response["choices"][0] = enhanced_response["choices"][0].copy()
        enhanced_response["choices"][0]["message"] = enhanced_response["choices"][0].get("message", {}).copy()
        enhanced_response["choices"][0]["message"]["content"] = final_content
    
    # 保留 _skill_context 兼容旧客户端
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
