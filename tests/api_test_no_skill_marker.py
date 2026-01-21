"""
API 接口测试脚本
通过 HTTP 请求调用 main.py 的 FastAPI 接口，可查看服务端日志
version init 非流式使用。通过 返回 _skill_context 传递skill上下文。
version marker 通过隐藏消息注释传递skill上下文。

使用方法:
    1. 先启动服务: python -m uvicorn src.main:app --reload
    2. 运行测试: python tests/api_test.py

配置:
    在 .env 文件中设置:
    - OPENAI_API_KEY: API 密钥
    - OPENAI_BASE_URL: API 地址
    - OPENAI_MODEL: 模型名称
"""
import sys
import asyncio
import httpx
from pathlib import Path

# 设置编码
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import config

# API 服务地址（使用 127.0.0.1 而非 0.0.0.0，因为 0.0.0.0 是服务端绑定地址，客户端需要用 127.0.0.1）
API_BASE_URL = f"http://127.0.0.1:{config.PORT}"


class APIClient:
    """API 客户端 - 通过 HTTP 调用 FastAPI 接口"""
    
    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url
        self.client = httpx.AsyncClient(timeout=60.0)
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
    
    async def chat(self, user_input: str, include_skill_tool: bool = True) -> str:
        """
        发送消息到 API 并获取回复
        
        Args:
            user_input: 用户输入
            include_skill_tool: 是否启用 Skill 工具
            
        Returns:
            助手回复内容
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
            "temperature": 0.7,
            "max_tokens": 2000,
            "thinking":{
                "type":"disabled"
            }
        }
        
        try:
            # 调用 API 接口
            response = await self.client.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload
            )
            response.raise_for_status()
            data = response.json()
            
            # 检查是否有 skill 上下文返回
            skill_context = data.get("_skill_context")
            if skill_context:
                # 使用服务端返回的完整消息链更新本地历史
                # 这样可以保留 tool_calls 和 tool 结果，维持 Skill 上下文
                self.messages = skill_context["messages"]
                print(f"\n🔧 已加载技能: {skill_context['skill_used']}")
                content = self.messages[-1].get("content", "") if self.messages else ""
                return content
            
            # 提取回复内容
            assistant_message = data.get("choices", [{}])[0].get("message", {})
            content = assistant_message.get("content", "")
            
            # 添加到消息历史
            self.messages.append({
                "role": "assistant",
                "content": content
            })
            
            return content
            
        except httpx.ConnectError:
            return "❌ 连接失败！请确保 API 服务已启动:\n   python -m uvicorn src.main:app --reload"
        except httpx.HTTPStatusError as e:
            return f"❌ HTTP 错误: {e.response.status_code} - {e.response.text}"
        except Exception as e:
            return f"❌ 请求错误: {str(e)}"
    
    async def list_skills(self) -> dict:
        """获取可用技能列表"""
        try:
            response = await self.client.get(f"{self.base_url}/v1/skills/list")
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"error": str(e)}
    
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
        print("对话历史:")
        print("=" * 50)
        for i, msg in enumerate(self.messages):
            role = msg["role"]
            content = msg.get("content", "")
            if content:
                preview = content[:100] + "..." if len(content) > 100 else content
                print(f"[{i}] {role}: {preview}")
        print("=" * 50)
    
    async def close(self):
        """关闭客户端"""
        await self.client.aclose()


async def main():
    """主函数 - 交互式 API 测试"""
    print("\n" + "=" * 60)
    print("🌐 API 接口测试 - 通过 HTTP 调用 FastAPI".center(50))
    print("=" * 60)
    
    client = APIClient()
    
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
    
    # 获取可用技能
    skills_info = await client.list_skills()
    if "skills" in skills_info:
        print(f"   已加载 {len(skills_info['skills'])} 个技能")
    
    # 加载系统提示词
    prompt_file = Path(__file__).parent.parent / "prompts" / "system_prompt.md"
    if prompt_file.exists():
        system_prompt = client.load_prompt_from_file(str(prompt_file))
        client.set_system_prompt(system_prompt)
        print(f"   ✅ 已加载提示词: {prompt_file.name}")
    
    print("\n" + "-" * 60)
    print("💡 命令说明:")
    print("   输入消息与 AI 对话（请求会发送到 API 服务）")
    print("   /clear   - 清除对话历史")
    print("   /history - 显示对话历史")
    print("   /skill   - 显示可用技能")
    print("   /quit    - 退出程序")
    print("-" * 60)
    print("📝 提示: 在 API 服务终端可以看到详细的调试日志")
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
            elif user_input.lower() == "/skill":
                skills_info = await client.list_skills()
                if "skills" in skills_info:
                    print("\n可用技能:")
                    for skill in skills_info["skills"]:
                        print(f"  - {skill['name']}: {skill['description']}")
                else:
                    print(f"获取技能列表失败: {skills_info}")
                continue
            
            # 发送消息到 API
            print("\n🤖 助手: ", end="", flush=True)
            response = await client.chat(user_input)
            print(response)
            
    except KeyboardInterrupt:
        print("\n\n👋 程序已终止")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
