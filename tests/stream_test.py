"""
流式转发功能测试脚本

测试场景:
1. 普通流式回复
2. 带思考模式的流式回复 
3. Skill 工具调用场景

使用方法:
    python tests/stream_test.py
"""
import sys
import asyncio
import json
import httpx
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import config

# 测试配置
API_BASE = "http://localhost:8000"


async def test_stream_basic():
    """测试基础流式回复"""
    print("\n" + "="*60)
    print("测试1: 基础流式回复")
    print("="*60)
    
    payload = {
        "model": config.OPENAI_MODEL,
        "messages": [
            {"role": "user", "content": "用一句话介绍下北京"}
        ],
        "stream": True,
        "include_skill_tool": False  # 不注入 Skill 工具
    }
    
    print("请求:", json.dumps(payload, ensure_ascii=False, indent=2))
    print("\n-----------------------响应流-----------------------")
    
    reasoning_started = False
    content_started = False
    async with httpx.AsyncClient(timeout=60.0) as client:
        async with client.stream("POST", f"{API_BASE}/v1/chat/completions", json=payload) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        print("\n[DONE]")
                    else:
                        try:
                            chunk = json.loads(data)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            reasoning = delta.get("reasoning_content", "")
                            if reasoning:
                                if not reasoning_started:
                                    print("========================================\n[思考中...] ", end="", flush=True)
                                    reasoning_started = True
                                print(reasoning, end="", flush=True)
                            if content:
                                if not content_started:
                                    print("\n========================================\n[回复] ", end="", flush=True)
                                    content_started = True
                                print(content, end="", flush=True)
                        except:
                            pass


async def test_stream_with_skill():
    """测试 Skill 工具调用的流式回复"""
    print("\n" + "="*60)
    print("测试2: Skill 工具调用场景")
    print("="*60)
    
    # 加载系统提示词
    prompt_file = Path(__file__).parent.parent / "prompts" / "system_prompt.md"
    system_content = ""
    if prompt_file.exists():
        import frontmatter
        with open(prompt_file, 'r', encoding='utf-8') as f:
            post = frontmatter.load(f)
            system_content = post.content
        print(f"已加载系统提示词: {prompt_file.name}")
    
    payload = {
        "model": config.OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": system_content} if system_content else None,
            {"role": "user", "content": "银行融资怎么操作？"}
        ],
        "stream": True,
        "strategy": "message",
        "include_skill_tool": True
    }
    
    # 过滤 None
    payload["messages"] = [m for m in payload["messages"] if m]
    
    print("请求:", json.dumps(payload, ensure_ascii=False, indent=2)[:500] + "...")
    print("\n-----------------------响应流-----------------------")
    
    full_response = ""
    reasoning_started = False
    content_started = False
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream("POST", f"{API_BASE}/v1/chat/completions", json=payload) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        print("\n[DONE]")
                    else:
                        try:
                            chunk = json.loads(data)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            reasoning = delta.get("reasoning_content", "")
                            tool_calls = delta.get("tool_calls", [])
                            
                            if reasoning:
                                if not reasoning_started:
                                    print("========================================\n[思考中...] ", end="", flush=True)
                                    reasoning_started = True
                                print(reasoning, end="", flush=True)
                            if content:
                                if not content_started:
                                    print("\n========================================\n[回复] ", end="", flush=True)
                                    content_started = True
                                print(content, end="", flush=True)
                                full_response += content
                            if tool_calls:
                                for tc in tool_calls:
                                    func = tc.get("function", {})
                                    if "name" in func:
                                        print(f"\n[工具调用: {func['name']}]", end="", flush=True)
                        except:
                            pass
    
    print(f"\n\n完整回复长度: {len(full_response)} 字符")


async def test_stream_with_params():
    """测试带额外参数的流式请求"""
    print("\n" + "="*60)
    print("测试3: 带额外参数的流式请求")
    print("="*60)
    
    payload = {
        "model": config.OPENAI_MODEL,
        "messages": [
            {"role": "user", "content": "写一首关于春天的短诗，不超过20个字"}
        ],
        "stream": True,
        "temperature": 0.9,
        "max_tokens": 100,
        "top_p": 0.95,
        "include_skill_tool": False
    }
    
    print("请求参数:", json.dumps({k: v for k, v in payload.items() if k != "messages"}, ensure_ascii=False))
    print("\n响应流:")
    
    reasoning_started = False
    content_started = False
    async with httpx.AsyncClient(timeout=60.0) as client:
        async with client.stream("POST", f"{API_BASE}/v1/chat/completions", json=payload) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        print("\n[DONE]")
                    else:
                        try:
                            chunk = json.loads(data)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            content = delta.get("content", "")
                            reasoning = delta.get("reasoning_content", "")
                            if reasoning:
                                if not reasoning_started:
                                    print("========================================\n[思考中...] ", end="", flush=True)
                                    reasoning_started = True
                                print(reasoning, end="", flush=True)
                            if content:
                                if not content_started:
                                    print("\n========================================\n[回复] ", end="", flush=True)
                                    content_started = True
                                print(content, end="", flush=True)
                        except:
                            pass


async def main():
    print("\n" + "="*60)
    print("🔄 流式转发功能测试".center(50))
    print("="*60)
    print(f"\n服务地址: {API_BASE}")
    print(f"模型: {config.OPENAI_MODEL}")
    
    try:
        # 检查服务是否运行
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{API_BASE}/health")
            if resp.status_code != 200:
                print("❌ 服务未运行，请先启动: python -m src.main")
                return
        print("✅ 服务连接正常\n")
        
        # 运行测试
        await test_stream_basic()
        await test_stream_with_params()
        await test_stream_with_skill()
        
        print("\n" + "="*60)
        print("✅ 所有测试完成")
        print("="*60)
        
    except httpx.ConnectError:
        print("❌ 无法连接服务，请先启动: python -m src.main")
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
