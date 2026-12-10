# Week 17 · 基于 Jev 的购物对话机器人

用阿里云 **Jev 决策模型**（`decision-model`）判断用户问题是否与购物相关，并把购物问题分类为
**售前 / 售后 / 物流 / 退换货**；每类由独立的 Agent 使用 **Qwen** 生成回复。非购物问题直接回答“不知道”，不调用回复模型。

## 架构

```text
用户消息
  │
  ▼
JevClassifier ── 一次 POST /compatible-mode/v1/systemone
  ├─ is_shopping : noul   → 是购物的概率（0–1）
  └─ category    : choice → pre_sale / after_sale / logistics / return_exchange
  │
  ├─ 概率 < SHOPPING_THRESHOLD（默认 0.5）
  │      → 固定回复“不知道”，不调用 Qwen
  │
  └─ 概率 ≥ 阈值 → 按 category 路由
         ├─ 售前咨询 Agent
         ├─ 售后支持 Agent
         ├─ 物流查询 Agent
         └─ 退换货 Agent
                └─ qwen-plus 生成回复
```

关键点：**Jev 只做结构化决策，不生成文本**；文本回复由 Qwen 完成。两者共用同一个
`DASHSCOPE_API_KEY`。

## 目录

```text
week17/01/
├── main.py                 # CLI：-q 单次 / 交互模式
├── server.py               # FastAPI + 静态网页
├── static/
│   ├── index.html          # 聊天页面
│   └── style.css
├── shopping_bot/
│   ├── config.py           # 环境变量配置
│   ├── schemas.py          # Decision / ChatRequest / ChatResponse
│   ├── jev.py              # Jev 客户端与响应校验
│   ├── llm.py              # Qwen 客户端（OpenAI 兼容）
│   ├── agents.py           # 四个类型 Agent + 提示词
│   └── workflow.py         # 分类 → 路由 → 回复
├── tests/
│   ├── test_jev.py
│   ├── test_workflow.py
│   └── test_api.py
├── .env.example
├── requirements.txt
└── requirements-dev.txt
```

## 快速开始

环境要求：Python 3.10+（开发环境 3.12）。

### 1. 配置 API Key

在千问AI平台 / DashScope 创建 API Key，然后复制示例配置：

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```

编辑 `.env`：

```dotenv
DASHSCOPE_API_KEY=sk-your-dashscope-api-key
```

### 2. 安装依赖

```bash
python -m venv .venv
# Windows Git Bash
source .venv/Scripts/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

已有 Python 环境时可跳过虚拟环境，直接安装依赖。

### 3. 命令行

```bash
# 单次提问
python main.py -q "我的快递到哪了"

# 显示购物概率、类型概率与 request_id
python main.py -q "收到货不合适怎么退" --debug

# 交互模式
python main.py
#   /debug  切换概率显示
#   /quit   退出
```

输出示例：

```text
机器人：请提供订单号或运单号，我帮你确认物流进度；你也可以在订单页查看最新轨迹。
[分类] 物流查询（logistics） 置信度 91%  Agent：物流查询 Agent
```

### 4. 网页

```bash
python server.py
# 或：uvicorn server:app --reload --port 8017
```

浏览器打开 <http://127.0.0.1:8017>。

## 意图分类与 Agent

| 类型 | Jev 选项 | Agent | 职责 |
| --- | --- | --- | --- |
| 售前 | `pre_sale` | 售前咨询 Agent | 商品信息、规格、价格、优惠、库存、选购建议 |
| 售后 | `after_sale` | 售后支持 Agent | 质量、维修、保修、安装使用、投诉、发票 |
| 物流 | `logistics` | 物流查询 Agent | 发货、快递、运单号、配送时效、地址修改、签收 |
| 退换货 | `return_exchange` | 退换货 Agent | 退货、换货、退款、七天无理由、退换运费 |

四个 Agent 各自有独立提示词和职责边界，不越权处理其他类型；提示词明确禁止编造商品参数、
订单状态、物流轨迹、退款结果等。

## Jev 请求与响应

请求（`shopping_bot/jev.py`）：

```json
{
  "model": "decision-model",
  "state": "我的快递到哪了",
  "questions": {
    "is_shopping": {
      "type": "noul",
      "instructions": "这条消息是否在咨询购买商品或服务相关的问题？",
      "criteria": {"true": "购物话题", "false": "与购物无关的话题"}
    },
    "category": {
      "type": "choice",
      "instructions": "如果这是购物问题，它属于哪一类？",
      "criteria": {
        "pre_sale": "购买前",
        "after_sale": "购买后",
        "logistics": "物流",
        "return_exchange": "退换货"
      }
    }
  }
}
```

响应：

```json
{
  "request_id": "7b986c65-...",
  "answers": {
    "is_shopping": {"type": "noul", "noul": 0.97},
    "category": {
      "type": "choice",
      "choice": "logistics",
      "confidence": 0.91,
      "probabilities": {"logistics": 0.91, "pre_sale": 0.02, "after_sale": 0.03, "return_exchange": 0.04}
    }
  }
}
```

- 端点：`POST https://maas.qianwenaiapi.com/compatible-mode/v1/systemone`
- 鉴权：`Authorization: Bearer $DASHSCOPE_API_KEY`
- 模型：`decision-model`（正式版；`decision-model-preview` 于 2026-12-14 下线）

## HTTP API

### `GET /api/health`

```json
{
  "status": "ok",
  "jev_model": "decision-model",
  "qwen_model": "qwen-plus",
  "shopping_threshold": 0.5,
  "configured": true
}
```

### `POST /api/chat`

请求：

```json
{"message": "我的快递到哪了"}
```

响应：

```json
{
  "reply": "请提供订单号或运单号……",
  "is_shopping": true,
  "shopping_probability": 0.97,
  "category": "logistics",
  "category_label": "物流查询",
  "confidence": 0.91,
  "probabilities": {"logistics": 0.91},
  "agent": "物流查询 Agent",
  "request_id": "7b986c65-..."
}
```

错误映射：

| 情况 | HTTP |
| --- | --- |
| 未配置 `DASHSCOPE_API_KEY` | 503 |
| Jev 调用失败 / 响应异常 | 502 |
| Qwen 调用失败 | 502 |
| 空消息 | 422 |

## 测试

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

测试使用假分类器、假文本模型和 `httpx.MockTransport`，**不访问真实 API、不需要密钥**，覆盖：

- Jev 响应解析、非法分类、越界概率；
- 请求端点、鉴权头、请求体格式；
- 四类购物问题路由到正确 Agent；
- 非购物兜底且不调用 Qwen；
- 阈值边界、自定义阈值；
- 缺密钥、Jev 异常、空消息；
- FastAPI 的 200 / 503 / 502 / 422 映射。

## 验证清单

| 输入 | 预期 |
| --- | --- |
| `这个手机支持5G吗` | 售前咨询 Agent |
| `屏幕坏了能保修吗` | 售后支持 Agent |
| `我的快递到哪了` | 物流查询 Agent |
| `收到货不合适怎么退` | 退换货 Agent |
| `今天天气怎么样` | 回复以“不知道”开头，不调用 Qwen |

```bash
python main.py -q "这个手机支持5G吗"
python main.py -q "屏幕坏了能保修吗"
python main.py -q "我的快递到哪了"
python main.py -q "收到货不合适怎么退"
python main.py -q "今天天气怎么样"
```

## 常见问题

- **HTTP 401**：`DASHSCOPE_API_KEY` 无效或未配置。检查 `.env` 是否在项目根目录。
- **中文乱码**：CLI 已自动把 stdout/stderr 设为 UTF-8；仍异常时可执行 `chcp 65001` 或设置 `PYTHONUTF8=1`。
- **不要用 `python -I` 运行**：隔离模式会影响本地 `shopping_bot` 包导入。
- **分类不理想**：可调整 `.env` 中的 `SHOPPING_THRESHOLD`，或修改 `shopping_bot/jev.py` 里两个问题的
  `instructions` / `criteria` 描述。
- **回复不理想**：修改 `shopping_bot/agents.py` 中对应 Agent 的提示词。

## 说明

本项目用于课堂作业演示。回复由大模型生成，不构成真实的订单、物流、售后或退款承诺；
涉及具体订单时，请以平台客服和订单页信息为准。
