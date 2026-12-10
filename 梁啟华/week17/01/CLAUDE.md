# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目范围

本目录是作业仓库 `hub-iCQD` 中 `梁啟华/week17/01` 的提交内容，实现一个基于 Jev 决策模型的购物对话机器人：

- Jev 判断问题是否与购物相关；非购物回答“不知道”；
- 购物问题分类为 **售前 / 售后 / 物流 / 退换货**；
- 每类由独立 Agent 使用 Qwen 生成回复。

Jev 官方文档：<https://platform.qianwenai.com/docs/api-reference/decision-model-api>。
Jev 只返回结构化决策（`noul` 概率、`choice` 分类），**不生成文本**，文本回复必须交给 Qwen。

## 常用命令

```bash
# 安装依赖
pip install -r requirements.txt
pip install -r requirements-dev.txt   # 含 pytest

# 配置：复制后填写 DASHSCOPE_API_KEY
cp .env.example .env

# 单元测试（不联网、不需要密钥）
python -m pytest -q

# CLI
python main.py -q "我的快递到哪了"
python main.py -q "收到货不合适怎么退" --debug
python main.py                         # 交互模式

# 网页（http://127.0.0.1:8017）
python server.py
```

不要用 `python -I` 运行本项目，隔离模式会影响本地 `shopping_bot` 包导入。

## 架构

两段式流程，入口在 `shopping_bot/workflow.py`：

```text
消息 → JevClassifier（shopping_bot/jev.py）
        ├─ is_shopping: noul  → 概率
        └─ category:   choice → pre_sale / after_sale / logistics / return_exchange
     → 概率 < shopping_threshold → 固定“不知道”兜底（不调用 Qwen）
     → 否则 AGENTS[category]（shopping_bot/agents.py）→ QwenChatClient（shopping_bot/llm.py）
```

关键文件：

- `shopping_bot/config.py`：`Settings` 统一读取 `.env`；`jev_endpoint` 拼出 systemone 地址。
- `shopping_bot/jev.py`：单次请求同时问 `is_shopping` 与 `category`；`parse_response` 是可单独测试的纯函数。
- `shopping_bot/agents.py`：四个 `ReplyAgent`，各自独立提示词与职责边界；`AGENTS` 字典用于路由。
- `shopping_bot/workflow.py`：依赖注入 `classifier` / `chat_client`，测试可传假实现。
- `main.py`：CLI；`server.py`：FastAPI + `static/` 页面，`create_app(workflow_factory=...)` 支持测试注入。

## 配置与约束

- `.env` 不提交；变量含义见 `.env.example`。Jev 与 Qwen 共用 `DASHSCOPE_API_KEY`。
- Jev 端点：`https://maas.qianwenaiapi.com/compatible-mode/v1/systemone`；模型 `decision-model`。
- Qwen 端点：`https://dashscope.aliyuncs.com/compatible-mode/v1`；模型 `qwen-plus`。
- 修改分类规则时同步改 `jev.py` 里的 `instructions` / `criteria`；修改回复风格时改 `agents.py`。
- 测试全部使用假实现与 `httpx.MockTransport`，不得在测试中调用真实 API 或写入真实密钥。

## 验证

```bash
python -m pytest -q
python main.py -q "这个手机支持5G吗"     # 售前
python main.py -q "屏幕坏了能保修吗"     # 售后
python main.py -q "我的快递到哪了"       # 物流
python main.py -q "收到货不合适怎么退"   # 退换货
python main.py -q "今天天气怎么样"       # 以“不知道”开头
```

仓库级约定：只修改 `梁啟华/` 名下文件；新增文件名避免空格与 `.`，使用 `-` 或 `_`。
