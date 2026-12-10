# 购物客服机器人（Jev + 多 Agent，前后端分离）

基于阿里云百炼 Jev（决策模型）的购物客服机器人：

- 用户提问与购物无关 → 直接回答“不知道”；
- 与购物相关 → Jev 判断为 **售前 / 售后 / 物流 / 退换货** 之一；
- 每类问题有独立的 Agent（独立提示词 + 独立知识工具）负责回复。

## 项目结构

```
作业一/
├── backend/                        # 后端（FastAPI）
│   ├── app/
│   │   ├── main.py                 # 应用入口：注册路由、托管前端
│   │   ├── core/
│   │   │   └── config.py           # 配置层：API Key、模型地址、阈值
│   │   ├── clients/
│   │   │   ├── jev_client.py       # 客户端层：Jev HTTP 通信
│   │   │   └── llm_client.py       # 客户端层：对话模型工厂
│   │   ├── schemas/
│   │   │   └── chat.py             # 数据模型层：请求/响应 Pydantic 模型
│   │   ├── services/
│   │   │   ├── classification_service.py  # 服务层：购物相关性 + 类型判断
│   │   │   └── chat_service.py            # 服务层：分类→路由→Agent→回复
│   │   ├── agents/
│   │   │   ├── registry.py         # Agent 层：类别 → Agent 注册表
│   │   │   ├── presale_agent.py    # 售前 Agent
│   │   │   ├── aftersale_agent.py  # 售后 Agent
│   │   │   ├── logistics_agent.py  # 物流 Agent
│   │   │   ├── return_agent.py     # 退换货 Agent
│   │   │   └── tools/
│   │   │       └── playbooks.py    # 各类型知识工具（演示用）
│   │   └── api/
│   │       ├── deps.py             # 接口层：依赖注入，组装各层
│   │       └── routes/
│   │           └── chat.py         # 接口层：/api/chat 路由
│   ├── run.py                      # 开发启动脚本
│   └── requirements.txt
├── frontend/                       # 前端（原生 HTML/CSS/JS）
│   ├── index.html
│   ├── style.css
│   └── app.js
└── .env.example                    # 环境变量模板
```

## 分层职责

| 层 | 目录 | 职责 |
| --- | --- | --- |
| 接口层 | `backend/app/api` | 参数校验、调用服务、转换 HTTP 错误 |
| 数据模型层 | `backend/app/schemas` | 定义前后端交互的数据结构 |
| 服务层 | `backend/app/services` | 业务编排：分类、路由、会话历史 |
| Agent 层 | `backend/app/agents` | 四类专属 Agent 及各自的工具 |
| 客户端层 | `backend/app/clients` | 封装 Jev 与对话模型的外部调用 |
| 配置层 | `backend/app/core` | 集中读取环境变量和默认配置 |
| 前端 | `frontend` | 聊天界面，调用后端 REST 接口 |

## 运行步骤

1. 安装依赖：

   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. 配置 API Key：把根目录 `.env.example` 复制为 `.env`，填写：

   ```
   DASHSCOPE_API_KEY=你的阿里云百炼Key
   ```

3. 启动后端（在 `backend` 目录下）：

   ```bash
   python run.py
   ```

4. 浏览器打开 <http://127.0.0.1:8000>，前端页面由后端直接托管。

   - 接口文档：<http://127.0.0.1:8000/docs>
   - 健康检查：<http://127.0.0.1:8000/api/health>

## 接口说明

### POST /api/chat

请求：

```json
{
  "session_id": "web-abc123",
  "message": "我买的手机屏幕碎了，能保修吗？"
}
```

响应：

```json
{
  "session_id": "web-abc123",
  "answer": "……",
  "is_shopping": true,
  "shopping_probability": 0.998,
  "category": "aftersale",
  "category_label": "售后",
  "category_confidence": 0.95
}
```

非购物问题返回 `"answer": "不知道"`，`is_shopping` 为 `false`。

### POST /api/chat/reset

```json
{ "session_id": "web-abc123" }
```

清空该会话的多轮上下文。

## 请求流程

```
浏览器 / 其它客户端
        │  POST /api/chat
        ▼
接口层 routes/chat.py
        ▼
服务层 ChatService
        ├─ ClassificationService ──► JevClient ──► 阿里云百炼 Jev
        │       └─ is_shopping + category
        ├─ 非购物 / 未命中四类 ──► 回答“不知道”
        └─ 命中类别 ──► 对应 Agent（售前 / 售后 / 物流 / 退换货）
                              └─ 调用知识工具生成回复
```

## 说明

- 会话历史保存在进程内存中，重启后端会丢失；生产环境可换成 Redis。
- `agents/tools/playbooks.py` 是课程演示用的固定知识，接入真实业务时应替换为知识库或业务接口。
- 前端与后端同源部署；若拆分部署，跨域配置已在 `main.py` 中开启。
