"""
多轮对话测试脚本，未走main 接口
与大模型真正对话，测试 Skill 功能

使用方法:
    python tests/chat_test.py

配置:
    在 .env 文件中设置:
    - OPENAI_API_KEY: API 密钥
    - OPENAI_BASE_URL: API 地址
    - OPENAI_MODEL: 模型名称
"""
import sys
import asyncio
import json
from pathlib import Path

# 设置编码
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.openai_client import OpenAIClient
from src.skill_loader import skill_loader
from src.config import config


class ChatSession:
    """对话会话管理"""
    
    def __init__(self, system_prompt: str = None):
        self.client = OpenAIClient()
        self.messages = []
        self.skills = skill_loader.load_all()
        
        # 加载系统提示词
        if system_prompt:
            self.messages.append({
                "role": "system",
                "content": system_prompt
            })
    
    def load_prompt_from_file(self, file_path: str):
        """从文件加载提示词"""
        import frontmatter
        with open(file_path, 'r', encoding='utf-8') as f:
            post = frontmatter.load(f)
        return post.content
    
    async def chat(self, user_input: str, use_skill_tool: bool = True) -> str:
        """
        发送消息并获取回复
        
        Args:
            user_input: 用户输入
            use_skill_tool: 是否启用 Skill 工具
            
        Returns:
            助手回复内容
        """
        # 添加用户消息
        self.messages.append({
            "role": "user",
            "content": user_input
        })
        
        # 构建工具列表
        tools = None
        if use_skill_tool and self.skills:
            skill_tool = skill_loader.build_skill_tool_definition()
            tools = [skill_tool]
        
        try:
            # 第一次调用
            response = await self.client.chat_completion(
                messages=self.messages,
                tools=tools,
                temperature=0.7,
                max_tokens=2000
            )
            
            assistant_message = response["choices"][0]["message"]
            tool_calls = assistant_message.get("tool_calls", [])
            
            # 检查是否有 Skill 工具调用
            skill_call = None
            for tc in tool_calls:
                if tc.get("function", {}).get("name") == "Skill":
                    skill_call = tc
                    break
            
            if skill_call:
                # 处理 Skill 调用
                assistant_content, final_response = await self._handle_skill_call(
                    skill_call, assistant_message, tools
                )
                return assistant_content
            else:
                # 直接返回回复
                content = assistant_message.get("content", "")
                self.messages.append({
                    "role": "assistant",
                    "content": content
                })
                return content
                
        except Exception as e:
            error_msg = f"API 调用错误: {str(e)}"
            print(f"\n❌ {error_msg}")
            return error_msg
    
    async def _handle_skill_call(self, skill_call, assistant_message, tools):
        """处理 Skill 工具调用"""
        # 解析 skill 名称
        args_str = skill_call.get("function", {}).get("arguments", "{}")
        args = json.loads(args_str)
        skill_name = args.get("command", "")
        
        print(f"\n🔧 正在调用技能: {skill_name}")
        
        # 获取 skill 内容
        skill = skill_loader.get_skill(skill_name)
        if not skill:
            return f"未找到技能: {skill_name}", None
        
        # 添加 assistant 工具调用
        self.messages.append({
            "role": "assistant",
            "content": None,
            "tool_calls": [skill_call]
        })
        
        # 添加工具结果（注入 skill 内容）
        skill_content = f"""<skill_content name="{skill_name}">
{skill.content}
</skill_content>

请根据以上知识库内容回答用户的问题。"""
        
        self.messages.append({
            "role": "tool",
            "tool_call_id": skill_call["id"],
            "content": skill_content
        })
        
        # 第二次调用（带 skill 上下文）
        response = await self.client.chat_completion(
            messages=self.messages,
            tools=tools,
            temperature=0.7,
            max_tokens=2000
        )
        
        final_message = response["choices"][0]["message"]
        content = final_message.get("content", "")
        
        self.messages.append({
            "role": "assistant",
            "content": content
        })
        
        return content, response
    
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
            elif msg.get("tool_calls"):
                print(f"[{i}] {role}: [工具调用]")
        print("=" * 50)
    
    async def close(self):
        """关闭会话"""
        await self.client.close()


async def main():
    """主函数 - 交互式对话测试"""
    print("\n" + "=" * 60)
    print("🤖 多轮对话测试 - Skill 功能演示".center(50))
    print("=" * 60)
    
    # 显示配置信息
    print(f"\n📋 配置信息:")
    print(f"   API 地址: {config.OPENAI_BASE_URL}")
    print(f"   模型: {config.OPENAI_MODEL}")
    print(f"   已加载 {len(skill_loader.get_all_skills())} 个技能")
    
    # 加载系统提示词
    prompt_file = Path(__file__).parent.parent / "prompts" / "system_prompt.md"
    system_prompt = None
    
    if prompt_file.exists():
        session = ChatSession()
        system_prompt = session.load_prompt_from_file(str(prompt_file))
        print(f"   ✅ 已加载提示词: {prompt_file.name}")
    
    # 创建会话
    session = ChatSession(system_prompt)
    
    print("\n" + "-" * 60)
    print("💡 命令说明:")
    print("   输入消息与 AI 对话")
    print("   /clear  - 清除对话历史")
    print("   /history - 显示对话历史")
    print("   /skill   - 显示可用技能")
    print("   /quit    - 退出程序")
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
                session.clear_history()
                print("✅ 对话历史已清除")
                continue
            elif user_input.lower() == "/history":
                session.show_history()
                continue
            elif user_input.lower() == "/skill":
                print("\n可用技能:")
                for name, skill in skill_loader.get_all_skills().items():
                    print(f"  - {name}: {skill.description}")
                continue
            
            # 发送消息
            print("\n🤖 助手: ", end="", flush=True)
            response = await session.chat(user_input)
            print(response)
            
    except KeyboardInterrupt:
        print("\n\n👋 程序已终止")
    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(main())
