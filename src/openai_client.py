"""
OpenAI API 客户端 - 调用上游 OpenAI 格式 API
"""
import httpx
from typing import List, Dict, Any, Optional

from .config import config


class OpenAIClient:
    """OpenAI API 客户端"""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        self.api_key = api_key or config.OPENAI_API_KEY
        self.base_url = (base_url or config.OPENAI_BASE_URL).rstrip("/")
        self.default_model = model or config.OPENAI_MODEL
        
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            timeout=120.0
        )
    
    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[Any] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        发送聊天完成请求
        
        Args:
            messages: 消息列表
            model: 模型名称
            tools: 工具定义列表
            tool_choice: 工具选择策略
            temperature: 温度参数
            max_tokens: 最大 token 数
            **kwargs: 其他参数
            
        Returns:
            API 响应
        """
        payload = {
            "model": model or self.default_model,
            "messages": messages,
        }
        
        if tools:
            payload["tools"] = tools
        if tool_choice is not None:
            payload["tool_choice"] = tool_choice
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        
        # 添加其他参数
        payload.update(kwargs)
        
        response = await self.client.post("/chat/completions", json=payload)
        response.raise_for_status()
        return response.json()
    
    async def chat_completion_stream(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs
    ):
        """
        流式聊天完成请求
        
        Args:
            messages: 消息列表
            model: 模型名称
            tools: 工具定义列表
            **kwargs: 其他参数 (temperature, max_tokens, top_p 等)
            
        Yields:
            原始 SSE 行 (bytes)
        """
        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": True,
        }
        
        if tools:
            payload["tools"] = tools
        
        # 添加所有其他参数
        for key, value in kwargs.items():
            if value is not None:
                payload[key] = value
        
        async with self.client.stream("POST", "/chat/completions", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    yield line
    
    async def close(self):
        """关闭客户端"""
        await self.client.aclose()


# 全局客户端实例
openai_client = OpenAIClient()
