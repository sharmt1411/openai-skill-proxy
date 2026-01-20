"""
配置模块 - 使用 python-dotenv 加载环境变量
"""
import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()


class Config:
    """应用配置"""
    
    # OpenAI API 配置
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4")
    
    # Skill 配置
    SKILL_STRATEGY: str = os.getenv("SKILL_STRATEGY", "message")  # "system" 或 "message"
    SKILLS_DIR: str = os.getenv("SKILLS_DIR", "skills")
    # 二次请求（附加Skill后）是否开启思考模式：true=保持原样, false=关闭思考
    SKILL_SECOND_CALL_THINKING: bool = os.getenv("SKILL_SECOND_CALL_THINKING", "false").lower() == "true"
    
    # 服务配置
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))


config = Config()
