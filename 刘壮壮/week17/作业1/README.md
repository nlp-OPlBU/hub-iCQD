# 作业 1：基于 JEV（阿里云云端）的购物多 Agent 对话机器人

基于阿里云百炼云端决策模型 **JEV（`decision-model-preview`）** 与 **LangChain** 实现的电商购物多 Agent 对话机器人。

## 功能特性

- **非购物问题拦截**：利用 JEV 判断用户提问是否与购物相关，非购物提问直接短路回复 `不知道`，不消耗下游对话模型 Token。
- **购物意图四分类**：一次 JEV 请求同时完成购物相关性判定（`noul`）与业务类型分类（`choice`）：
  - **售前（`pre_sale`）**：商品参数、尺码规格、库存、活动优惠、选购建议
  - **售后（`after_sale`）**：质量故障、保修维修、使用指导、发票问题
  - **物流（`logistics`）**：发货时效、快递进度、修改地址、催件/丢件
  - **退换货（`return_exchange`）**：7 天无理由、退货退款、换货流程、运费险
- **独立领域 Agent 回复**：为上述 4 类问题分别定义了独立的 Agent（专属系统提示词 + 专属规范 `@tool` 工具），并支持多轮对话上下文。

## 目录结构

```text
homework/作业1/
├── README.md                # 项目使用说明
├── requirements.txt         # Python 依赖列表
├── doc/
│   ├── 核心流程设计.md      # 架构设计、JEV 接口 Payload、路由规则与模块说明
│   └── JEV调用技术文档.md   # 千问决策模型 systemone 的请求、响应、题型与错误码
├── .env.example             # 环境变量配置模板
├── config.py                # 环境变量与常量配置加载
├── jev_router.py            # 阿里云云端 JEV 决策模型路由封装
├── agents.py                # 售前/售后/物流/退换货 4 个独立 Agent 定义
├── chatbot.py               # 对话机器人核心编排（路由 + 短路 + Agent 分发）
└── main.py                  # CLI 入口（支持交互式对话与 --demo 演示模式）
```

详细架构与接口设计请参考：[doc/核心流程设计.md](doc/核心流程设计.md)。决策模型的调用参数、题型和错误码见 [doc/JEV调用技术文档.md](doc/JEV调用技术文档.md)。

## 快速开始

### 1. 安装依赖

```bash
cd homework/作业1
python3 -m pip install -r requirements.txt
```

`requirements.txt` 中的直接依赖：

| 包 | 用途 |
| :--- | :--- |
| `langchain>=1.0` | 领域 Agent（`create_agent`）与 `@tool` 工具定义 |
| `langchain-openai>=1.0` | 兼容 OpenAI 协议的对话模型（`ChatOpenAI`） |
| `python-dotenv>=1.0` | 从 `.env` 加载 API Key 与模型配置 |

### 2. 配置环境变量

在 `homework/作业1/` 目录下复制 `.env.example` 为 `.env`，并填入有效的 API Key：

```bash
cd homework/作业1
cp .env.example .env
```

`.env` 配置项说明：

| 变量名 | 是否必填 | 说明 |
| :--- | :--- | :--- |
| `DASHSCOPE_API_KEY` | 必填 | 阿里云百炼 API Key，用于调用云端 JEV 决策模型 |
| `OPENAI_API_KEY` | 必填 | 对话模型 API Key（兼容 OpenAI 协议，供 4 个领域 Agent 使用） |
| `OPENAI_BASE_URL` | 可选 | 对话模型兼容接口地址（如百炼兼容地址 `https://dashscope.aliyuncs.com/compatible-mode/v1`） |
| `OPENAI_MODEL` | 可选 | 对话模型名称，默认 `qwen-plus` |
| `JEV_URL` | 可选 | JEV 接口地址，默认阿里云北京地域兼容接口 |
| `JEV_MODEL` | 可选 | JEV 模型名称，默认 `decision-model-preview` |
| `SHOPPING_THRESHOLD` | 可选 | 判定为购物相关的概率阈值，默认 `0.5` |

> 说明：程序会优先读取系统环境变量与 `homework/作业1/.env`；若本地未配置，会自动尝试回退读取 `../../jev模型/.env`。

### 3. 运行程序

#### 方式一：批量演示模式（推荐验收）

自动测试非购物、售前、物流、售后、退换货 5 类典型问题，并打印 JEV 路由结果与最终回复：

```bash
python3 main.py --demo
```

#### 方式二：交互式多轮对话模式

```bash
python3 main.py
```

交互模式内置命令：
- `reset`：清空当前多轮对话历史
- `exit` / `quit` / `q`：退出程序

## 示例路由效果

| 用户提问示例 | JEV 分类结果 | 路由目标 / 最终回复 |
| :--- | :--- | :--- |
| 今天北京天气怎么样？帮我写一首诗。 | `is_shopping=False` / `other` | 短路返回：`不知道` |
| 这款羽绒服 175cm 70kg 穿什么尺码？有满减吗？ | `pre_sale`（售前） | 售前咨询 Agent 回复 |
| 昨天刚收到的蓝牙耳机左耳没声音，怎么保修？ | `after_sale`（售后） | 售后服务 Agent 回复 |
| 快递一直停在中转站不动，能帮忙催一下吗？ | `logistics`（物流） | 物流配送 Agent 回复 |
| 买的衣服尺码偏小，想 7 天无理由换大一码 | `return_exchange`（退换货） | 退换货处理 Agent 回复 |

## 常见问题

- **`HTTP 401: invalid_api_key` / `API-key is blocked`**：请检查 `homework/作业1/.env` 中的 `DASHSCOPE_API_KEY` 是否有效，并确认其已开通阿里云百炼 `decision-model-preview` 权限。
- **领域 Agent 调用报错**：请确认 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和 `OPENAI_MODEL` 配置匹配且模型可用。
