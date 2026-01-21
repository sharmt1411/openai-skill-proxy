# Skill API

[中文文档](README.md) | English

An OpenAI-compatible API service implementing the [Claude Agent Skills](https://leehanchung.github.io/blogs/2025/10/26/claude-skills-deep-dive/) design concept, featuring Skill meta-tool support.

## Features

- ✨ **Skill Meta-tool**: LLM autonomously decides when to invoke skills
- 📁 **Auto Discovery**: Scans `skills/` directory to load `.md` format skill files
- 🔄 **Two Injection Strategies**:
  - System prompt replacement (`{{SKILL}}` placeholder)
  - Message injection (clearable/switchable)
- 🔌 **OpenAI Compatible**: Standard `/v1/chat/completions` endpoint

---

## Project Structure

```
openai-skill-proxy/
├── src/                          # Source code directory
│   ├── __init__.py
│   ├── main.py                   # FastAPI main service entry
│   ├── config.py                 # Configuration management (env variables)
│   ├── models.py                 # Pydantic data models
│   ├── skill_loader.py           # Skill loader (scan & parse .md files)
│   ├── skill_marker.py           # Skill marker processing (extract/append/remove)
│   ├── openai_client.py          # OpenAI API client
│   ├── strategy_system.py        # Strategy 1: System prompt replacement
│   └── strategy_message.py       # Strategy 2: Message injection
│
├── skills/                       # Skill definitions directory
│   ├── 发票.md                   # Invoice Q&A knowledge base
│   ├── 融资.md                   # Financing Q&A knowledge base
│   ├── translator.md             # Translator skill
│   ├── summarizer.md             # Summarizer skill
│   └── code-review.md            # Code review skill
│
├── prompts/                      # Prompt templates directory
│   └── system_prompt.md          # Multi-turn conversation system prompt
│
├── tests/                        # Test scripts directory
│   ├── test_skill.py             # Skill loading test (interactive)
│   ├── run_test.py               # Non-interactive test
│   └── chat_test.py              # Multi-turn conversation test
│
├── .env                          # Environment variables configuration
├── requirements.txt              # Python dependencies
└── README.md                     # Project documentation
```

---

## Core Workflow

### Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                           User Request                               │
│                    POST /v1/chat/completions                        │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                          FastAPI Service                            │
│                          (main.py)                                  │
├─────────────────────────────────────────────────────────────────────┤
│  1. Parse request parameters                                        │
│  2. Inject Skill tool definition into tools list                    │
│  3. Call upstream LLM API                                           │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                         ┌──────────┴──────────┐
                         ▼                      ▼
              ┌──────────────────┐    ┌──────────────────┐
              │  LLM didn't call │    │  LLM called Skill │
              │  Skill - return  │    │  function_call    │
              └──────────────────┘    └──────────────────┘
                                              │
                                              ▼
                              ┌───────────────────────────────┐
                              │    Handle Skill Tool Call     │
                              │   handle_skill_tool_call()    │
                              ├───────────────────────────────┤
                              │  1. Parse skill name          │
                              │  2. Get content from loader   │
                              │  3. Apply injection strategy  │
                              └───────────────────────────────┘
                                              │
                         ┌────────────────────┴────────────────────┐
                         ▼                                          ▼
              ┌──────────────────────┐              ┌──────────────────────┐
              │   Strategy 1: system │              │   Strategy 2: message │
              │   Replace {{SKILL}}  │              │   Inject user message │
              │   placeholder        │              │   with <skill> tags   │
              └──────────────────────┘              └──────────────────────┘
                         │                                          │
                         └────────────────────┬────────────────────┘
                                              ▼
                              ┌───────────────────────────────┐
                              │    Second LLM API Call        │
                              │    (with skill context)       │
                              └───────────────────────────────┘
                                              │
                                              ▼
                              ┌───────────────────────────────┐
                              │       Return Final Response   │
                              └───────────────────────────────┘
```

### Skill Tool Call Flow

```
User: "How to apply for bank financing?"
           │
           ▼
┌─────────────────────────────────────┐
│  First LLM Call                     │
│  (with Skill tool definition)       │
└─────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────┐
│  LLM returns tool_calls:            │
│  {                                  │
│    "name": "Skill",                 │
│    "arguments": {"command": "融资"} │
│  }                                  │
└─────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────┐
│  Load skills/融资.md content        │
│  Inject into message list           │
└─────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────┐
│  Second LLM Call                    │
│  (with knowledge base context)      │
└─────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────┐
│  LLM responds with KB content:      │
│  "The financing process is..."      │
└─────────────────────────────────────┘
```

---

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```bash
cp .env.example .env
# Edit .env with your API configuration
```

**.env Configuration**:

```env
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4
SKILL_STRATEGY=message                    # system or message
SKILLS_DIR=skills
SKILL_SECOND_CALL_THINKING=false          # Enable thinking for second request
```

| Configuration                | Description                                                               |
| ---------------------------- | ------------------------------------------------------------------------- |
| `SKILL_STRATEGY`             | Skill injection strategy: `system` (placeholder) or `message` (injection) |
| `SKILL_SECOND_CALL_THINKING` | Enable thinking mode for second request: `true`=keep, `false`=disable     |

> **About Second Thinking**: When a Skill call is detected, the system injects skill content and initiates a second request. Setting to `false` avoids re-executing the thinking process, speeding up response time.

### 3. Start the Service

```bash
python -m src.main
```

The service will start at `http://localhost:8000`.

### 4. Multi-turn Conversation Test

```bash
python tests/chat_test.py
```

---

## API Endpoints

### Chat Completions

```bash
POST /v1/chat/completions
```

**Request Example**:

```json
{
  "model": "gpt-4",
  "messages": [{ "role": "user", "content": "Review this code: print(hello)" }],
  "strategy": "message"
}
```

When the LLM determines a skill is needed, it automatically calls the `Skill` tool, and the system injects the corresponding skill prompt.

### Extended Parameters

| Parameter            | Type                  | Description                                                         |
| -------------------- | --------------------- | ------------------------------------------------------------------- |
| `strategy`           | `system` \| `message` | Injection strategy (default from env variable)                      |
| `include_skill_tool` | `boolean`             | Include Skill tool (**enabled by default**, set `false` to disable) |
| `stream`             | `boolean`             | Enable streaming output (default `false`)                           |
| `top_p`              | `float`               | Sampling parameter (passed to upstream)                             |
| `temperature`        | `float`               | Temperature parameter (passed to upstream)                          |
| `max_tokens`         | `integer`             | Maximum tokens (passed to upstream)                                 |

### Streaming Requests

Supports SSE streaming output with `stream: true`:

```json
{
  "model": "gpt-4",
  "messages": [{ "role": "user", "content": "Hello" }],
  "stream": true
}
```

**Streaming Skill Call Handling**:

When a `Skill` tool call is detected in streaming response:

1. Already output content (thinking/text) **continues forwarding**, connection not interrupted
2. System injects Skill content and initiates **second request**
3. Second request response **appends** to the current stream

```
User Request → Streaming Output(thinking)... → Skill Detected → Inject Skill → Second Request → Append Response → [DONE]
```

> If the first tool call is **not Skill**, all content is passed through without interception.

### Skill Management

```bash
GET  /v1/skills/list    # List all skills
GET  /v1/skills/reload  # Reload skills
POST /v1/skills/clear   # Clear skill injections from messages
```

---

## Creating Skills

Create a `.md` file in the `skills/` directory:

```markdown
---
name: my-skill
description: Skill description for LLM decision-making
---

You are a professional XXX...

## Workflow

...
```

**Skill File Format Requirements**:

- Must include YAML frontmatter
- `name`: Skill name (used for LLM invocation)
- `description`: Skill description (LLM uses this to decide when to call)
- Body content: Skill's knowledge base or instructions

---

## Two Injection Strategies

### Strategy Comparison

| Strategy    | Trigger Condition                   | Message Chain Structure                | Features                                          |
| ----------- | ----------------------------------- | -------------------------------------- | ------------------------------------------------- |
| **system**  | system message contains `{{SKILL}}` | Replace placeholder + tool_calls chain | Suitable for fixed templates, auto-clears history |
| **message** | Default strategy                    | tool_calls chain + user message        | Flexible, supports clear/switch                   |

---

### Strategy 1: System Prompt Replacement (`strategy: system`)

Use the `{{SKILL}}` placeholder in system message; skill content replaces this placeholder:

**Request Example**:

```json
{
  "messages": [
    {
      "role": "system",
      "content": "You are an assistant.\n\n{{SKILL}}<--Prompt must include Skill placeholder for replacement."
    },
    { "role": "user", "content": "How to apply for ICBC financing?" }
  ],
  "strategy": "system"
}
```

**Message Chain Flow**:

```
Original messages:
├── system: "You are an assistant.\n\n{{SKILL}}"
└── user: "How to apply for ICBC financing?"
        │
        ▼ (First LLM call, returns tool_calls)
        │
After applying skill:
├── system: "You are an assistant.\n\n[SKILL_CONTENT][融资.md content...][/SKILL_CONTENT]"  ← Wrapped with markers
├── user: "How to apply for ICBC financing?"
├── assistant: { tool_calls: [{ name: "Skill", arguments: { command: "融资" } }] }
└── tool: "The '融资' skill has been loaded into system prompt."
        │
        ▼ (Second LLM call)
        │
Final response: "The ICBC financing process is as follows..."
```

**Multi-turn Conversation Handling**:

In system mode during multi-turn conversations, if the user switches to a different skill topic, the system will:

1. **Auto-clear** previous Skill tool call records from history (`assistant` `tool_calls` and corresponding `tool` messages)
2. **Restore placeholder**: Replace `[SKILL_CONTENT]old content[/SKILL_CONTENT]` with `{{SKILL}}`
3. **Replace with new skill**: Replace placeholder with new skill content

---

### Strategy 2: Message Injection (`strategy: message`, Recommended)

Skill content is injected as a new user message, supporting clear and switch:

**Request Example**:

```json
{
  "messages": [
    { "role": "user", "content": "How to apply for ICBC financing?" }
  ],
  "strategy": "message"
}
```

**Message Chain Flow**:

```
Original messages:
└── user: "How to apply for ICBC financing?"
        │
        ▼ (First LLM call, returns tool_calls)
        │
After applying skill:
├── user: "How to apply for ICBC financing?"
├── assistant: { tool_calls: [{ name: "Skill", arguments: { command: "融资" } }] }
├── tool: "The '融资' skill is loading"
└── user: "[SKILL_INJECTION:融资]\n[融资.md content...]\n[/SKILL_INJECTION]\nPlease answer based on the above skill knowledge base."
        │
        ▼ (Second LLM call)
        │
Final response: "The ICBC financing process is as follows..."
```

**Clear Injected Skills**:

```bash
POST /v1/skills/clear
{"messages": [...]}
```

---

## Skill Markers and Context Restoration

To enable standard OpenAI clients (that don't handle `_skill_context`) to maintain Skill context across multi-turn conversations, the server appends an **invisible marker** at the end of replies when a Skill is first loaded:

```html
<!-- @skill:skill_name -->
```

### How It Works

```
【First Skill Trigger】
User: "How does financing work?"
     ↓
LLM calls Skill("融资") → Inject knowledge base → Generate response
     ↓
Server returns assistant: "The financing process is as follows...<!-- @skill:融资 -->"
     ↓
Client saves assistant message (including marker)


【Follow-up Questions】
User: "What are the fees?"
     ↓
Client sends messages (including history with marker)
     ↓
Server detects <!-- @skill:融资 --> marker
     ↓
Auto-restore Skill context (rebuild tool_call chain + inject knowledge base)
     ↓
LLM answers directly (no need to call Skill tool again)
     ↓
Return response (no new marker appended)
```

### Restoration Mechanism

When the server detects a Skill marker in history, it automatically:

1. **Rebuilds tool_call chain**: Generate random ID, insert complete `assistant(tool_calls)` + `tool(result)` messages
2. **Injects Skill content**: According to strategy, inject into system prompt or messages
3. **Insertion position**: Before the first marked assistant message
4. **Cleans markers**: Remove all markers from assistant messages before calling LLM (LLM should not see these markers)

### Marker Rules

| Scenario                 | Append Marker? |
| ------------------------ | -------------- |
| First Skill call         | ✅ Yes         |
| Follow-up (preload mode) | ❌ No          |
| Switch to new Skill      | ✅ New marker  |
| Non-Skill conversation   | ❌ No          |

> **Note**: Markers are only used to pass context between frontend and server, they are never sent to the LLM model.

---

## Test Scripts

| Script                      | Description                                 |
| --------------------------- | ------------------------------------------- |
| `tests/api_test.py`         | Multi-turn conversation test (real API)     |
| `tests/stream_test.py`      | Streaming conversation test (real API)      |
| `tests/stream_chat_test.py` | Streaming multi-turn (verify Skill markers) |
| `tests/test_marker.py`      | Skill marker module unit tests              |

---

## Limitations

The Skill tool can only call one skill at a time; parallel calls are not supported.

## License

MIT
