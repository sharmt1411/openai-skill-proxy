# Skill API

基于 [Claude Agent Skills](https://leehanchung.github.io/blogs/2025/10/26/claude-skills-deep-dive/) 设计理念实现的 OpenAI 格式 API 服务，支持 Skill 元工具。

## 特性

- ✨ **Skill 元工具**：LLM 自主决定何时调用技能
- 📁 **自动发现**：扫描 `skills/` 目录加载 `.md` 格式的技能文件
- 🔄 **两种注入策略**：
  - 系统提示词替换（`{{SKILL}}` 占位符）
  - 消息注入（可清除/切换）
- 🔌 **OpenAI 兼容**：标准 `/v1/chat/completions` 接口

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填写 API 配置
```

### 3. 启动服务

```bash
python -m src.main
```

服务将在 `http://localhost:8000` 启动。

## API 接口

### 聊天完成

```bash
POST /v1/chat/completions
```

**请求示例**：

```json
{
  "model": "gpt-4",
  "messages": [{ "role": "user", "content": "帮我审查这段代码: print(hello)" }],
  "strategy": "message"
}
```

当 LLM 判断需要使用技能时，会自动调用 `Skill` 工具，系统将注入对应技能的提示词。

### 扩展参数

| 参数                 | 类型                  | 说明                               |
| -------------------- | --------------------- | ---------------------------------- |
| `strategy`           | `system` \| `message` | 注入策略（默认从环境变量读取）     |
| `include_skill_tool` | `boolean`             | 是否包含 Skill 工具（默认 `true`） |

### 技能管理

```bash
GET  /v1/skills/list    # 列出所有技能
GET  /v1/skills/reload  # 重新加载技能
POST /v1/skills/clear   # 清除消息中的技能注入
```

## 创建技能

在 `skills/` 目录创建 `.md` 文件：

```markdown
---
name: my-skill
description: 技能描述，用于 LLM 决策是否调用
---

你是一个专业的 XXX...

## 工作流程

...
```

## 两种注入策略

### 方案一：系统提示词替换

在 system 消息中使用 `{{SKILL}}` 占位符：

```json
{
  "messages": [
    { "role": "system", "content": "你是助手。\n\n{{SKILL}}" },
    { "role": "user", "content": "..." }
  ],
  "strategy": "system"
}
```

### 方案二：消息注入（推荐）

技能内容作为新的 user 消息注入，支持清除和切换：

```json
{
  "messages": [...],
  "strategy": "message"
}
```

清除已注入的技能：

```bash
POST /v1/skills/clear
{"messages": [...]}
```

## License

MIT
