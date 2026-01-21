"""
多轮对话流式测试脚本
支持流式展示思考内容和回复内容，验证 Skill 标记功能

使用方法:
    1. 先启动服务: python -m uvicorn src.main:app --reload
    2. 运行测试: python tests/stream_chat_test.py
"""
import sys
import asyncio
import httpx
import json
from pathlib import Path

# 设置编码
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import config

# API 服务地址
API_BASE_URL = f"http://127.0.0.1:{config.PORT}"


class StreamChatClient:
    """流式多轮对话客户端"""
    
    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url
        self.client = httpx.AsyncClient(timeout=120.0)
        self.messages = []
    
    def load_prompt_from_file(self, file_path: str) -> str:
        """从文件加载提示词"""
        import frontmatter
        with open(file_path, 'r', encoding='utf-8') as f:
            post = frontmatter.load(f)
        return post.content
    
    def set_system_prompt(self, content: str):
        """设置系统提示词"""
        self.messages = [{"role": "system", "content": content}]
    
    async def chat_stream(self, user_input: str, include_skill_tool: bool = True) -> str:
        """
        流式发送消息并实时展示回复
        
        Args:
            user_input: 用户输入
            include_skill_tool: 是否启用 Skill 工具
            
        Returns:
            完整的助手回复内容
        """
        # 添加用户消息
        self.messages.append({
            "role": "user",
            "content": user_input
        })
        
        # 构建请求体
        payload = {
            "model": config.OPENAI_MODEL,
            "messages": self.messages,
            "include_skill_tool": include_skill_tool,
            "stream": True,
            "temperature": 0.7,
            "max_tokens": 2000,
        }
        
        full_content = ""
        full_reasoning = ""
        current_section = None  # 'thinking' or 'content'
        
        try:
            async with self.client.stream(
                "POST",
                f"{self.base_url}/v1/chat/completions",
                json=payload
            ) as response:
                response.raise_for_status()
                
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    
                    data_str = line[6:]
                    if data_str.strip() == "[DONE]":
                        break
                    
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    
                    choices = chunk.get("choices", [])
                    if not choices:
                        continue
                    
                    delta = choices[0].get("delta", {})
                    
                    # 处理思考内容
                    reasoning = delta.get("reasoning_content", "")
                    if reasoning:
                        if current_section != "thinking":
                            if current_section is not None:
                                print()  # 换行
                            print("\n💭 [思考中] ", end="", flush=True)
                            current_section = "thinking"
                        print(reasoning, end="", flush=True)
                        full_reasoning += reasoning
                    
                    # 处理回复内容
                    content = delta.get("content", "")
                    if content:
                        if current_section != "content":
                            if current_section is not None:
                                print()  # 换行
                            print("\n🤖 [回复] ", end="", flush=True)
                            current_section = "content"
                        print(content, end="", flush=True)
                        full_content += content
                
                print()  # 最后换行
            
            # 添加到消息历史（包含标记）
            self.messages.append({
                "role": "assistant",
                "content": full_content
            })
            
            return full_content
            
        except httpx.ConnectError:
            return "❌ 连接失败！请确保 API 服务已启动:\n   python -m uvicorn src.main:app --reload"
        except httpx.HTTPStatusError as e:
            return f"❌ HTTP 错误: {e.response.status_code}"
        except Exception as e:
            return f"❌ 请求错误: {str(e)}"
    
    async def health_check(self) -> bool:
        """健康检查"""
        try:
            response = await self.client.get(f"{self.base_url}/health")
            return response.status_code == 200
        except:
            return False
    
    def clear_history(self):
        """清除对话历史（保留系统提示词）"""
        if self.messages and self.messages[0]["role"] == "system":
            system_msg = self.messages[0]
            self.messages = [system_msg]
        else:
            self.messages = []
    
    def show_history(self):
        """显示对话历史"""
        print("\n" + "=" * 50)
        print("📜 对话历史:")
        print("=" * 50)
        for i, msg in enumerate(self.messages):
            role = msg["role"]
            content = msg.get("content", "")
            if content:
                # 检查是否有 Skill 标记
                has_marker = "<!-- @skill:" in content
                marker_info = " [有Skill标记]" if has_marker else ""
                preview = content[:80] + "..." if len(content) > 80 else content
                # 替换换行符便于显示
                preview = preview.replace("\n", "\\n")
                print(f"[{i}] {role}{marker_info}: {preview}")
        print("=" * 50)
    
    async def close(self):
        """关闭客户端"""
        await self.client.aclose()


async def main():
    """主函数 - 交互式流式多轮对话测试"""
    print("\n" + "=" * 60)
    print("🌊 流式多轮对话测试 - Skill 标记验证")
    print("=" * 60)
    
    client = StreamChatClient()
    
    # 健康检查
    print("\n🔍 检查 API 服务状态...")
    if await client.health_check():
        print("   ✅ API 服务运行正常")
    else:
        print("   ❌ API 服务未启动!")
        print("   请先运行: python -m uvicorn src.main:app --reload")
        await client.close()
        return
    
    # 显示配置信息
    print(f"\n📋 配置信息:")
    print(f"   API 地址: {API_BASE_URL}")
    print(f"   模型: {config.OPENAI_MODEL}")
    
    # 加载系统提示词
    prompt_file = Path(__file__).parent.parent / "prompts" / "system_prompt.md"
    if prompt_file.exists():
        system_prompt = client.load_prompt_from_file(str(prompt_file))
        client.set_system_prompt(system_prompt)
        print(f"   ✅ 已加载提示词: {prompt_file.name}")
    
    print("\n" + "-" * 60)
    print("💡 命令说明:")
    print("   直接输入消息进行对话（流式展示思考和回复）")
    print("   /clear   - 清除对话历史")
    print("   /history - 显示对话历史（查看 Skill 标记）")
    print("   /quit    - 退出程序")
    print("-" * 60)
    print("📝 提示: 先问 Skill 相关问题，再追问，观察标记传递")
    print("-" * 60)
    
    try:
        while True:
            # 获取用户输入
            user_input = input("\n👤 你: ").strip()
            
            if not user_input:
                continue
            
            # 处理命令
            if user_input.lower() == "/quit":
                print("\n👋 再见!")
                break
            elif user_input.lower() == "/clear":
                client.clear_history()
                print("✅ 对话历史已清除")
                continue
            elif user_input.lower() == "/history":
                client.show_history()
                continue
            
            # 发送消息并流式展示
            await client.chat_stream(user_input)
            
    except KeyboardInterrupt:
        print("\n\n👋 程序已终止")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
