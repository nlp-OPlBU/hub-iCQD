# 作业 2：实时语音模拟面试机器人（实时打分 + 赛后建议 Agent 改进版）

基于 `voice-realtime-interview-agent` 实时语音模拟面试项目进行功能增强，在保留「面试准备 → 豆包 Seeduplex 实时语音面试 → JEV 面试后量化终评」完整链路的基础上，新增 **面试期间每 1 分钟实时打分** 与 **面试结束后候选人建议 Agent** 两项核心能力。

## 核心改进特性

- **面试期间每 1 分钟实时打分**：
  - 通话启动后由独立后台守护线程按周期（默认 `60` 秒）触发轻量级 JEV 阶段打分（单次请求覆盖 `overall` + 五大能力维度），不阻塞实时语音链路；
  - 若候选人尚未发言或本分钟无新增对话，自动跳过避免无效调用；
  - 每次实时打分追加归档至 `data/<session-id>/live_evaluations.jsonl`，并通过现有 SSE 通道推送 `local.live_score` 事件到前端，实时展示当前得分、涨跌变化、五维进度条及分钟级折线趋势。
- **面试结束后候选人建议 Agent**：
  - 面试结束并完成 JEV 终评后，自动调用独立的 `PostInterviewAdvisorAgent`（基于 `OpenAI Agents SDK` 结构化输出）；
  - 综合岗位信息、简历、题目与私有参考要点（`expected_points`）、完整转写、JEV 终评得分/逐题状态以及过程分钟级打分轨迹，生成包含 **总体复盘、表现亮点、核心短板、过程节奏点评、能力维度诊断、逐题优化建议、短期行动计划** 的个性化建议；
  - 建议内容同步写入 `report.json` 与可下载的 `summary.md`，并在前端终评报告与历史记录弹窗中展示；若建议模型不可用则自动降级，不影响 JEV 终评报告返回。

## 目录结构

```text
homework/作业2/
├── README.md                        # 项目使用说明
├── doc/
│   └── 改进方案.md                  # 架构设计、协议定义、数据模型与验证方案
├── .env.example                     # 环境变量配置模板
├── config.py                        # 环境变量加载（含实时打分周期与建议 Agent 配置）
├── main_server.py                   # FastAPI/ASGI 启动入口
├── requirements.txt                 # Python 依赖列表
├── agent/
│   ├── interview_preparation.py     # 面试准备：根据岗位与简历生成题目及参考要点
│   ├── realtime_interviewer.py      # 实时语音会话管理 + 每分钟定时实时打分线程
│   ├── live_interview_scoring.py    # [新增] 面试期间轻量 JEV 实时阶段打分
│   ├── post_interview_evaluator.py  # 面试后 JEV 两阶段终评（逐题状态 + 完整打分）
│   ├── post_interview_advisor.py    # [新增] 面试后候选人复盘与提升建议 Agent
│   └── base/                        # JEV HTTP 客户端与 OpenAI Agents SDK 客户端
├── api/doubao.py                    # 豆包 Seeduplex 实时语音 WebSocket 适配
├── models/                          # Pydantic 数据模型（含 LiveScoreSnapshot、CandidateAdvice）
├── router/                          # FastAPI 路由（准备、语音会话、WS、SSE、终评、历史）
├── service/                         # 业务编排（评估串联 JEV + 建议 Agent、报告组装、摘要渲染）
├── storage/archive.py               # 单场面试本地归档（transcript / live_evaluations / report / summary）
└── static/                          # 前端页面（含新增 live-score.js 实时评分面板与建议卡片）
```

详细改进设计与接口协议请参考：[doc/改进方案.md](doc/改进方案.md)。

## 快速开始

### 1. 安装依赖

```bash
cd homework/作业2
python3 -m pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env`，并填入有效的密钥与服务地址：

```bash
cp .env.example .env
```

`.env` 核心配置说明：

| 变量名 | 是否必填 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `DOUBAO_API_KEY` | 必填 | — | 豆包 Seeduplex 实时语音服务密钥 |
| `UPSTREAM_HOST` / `UPSTREAM_PATH` / `UPSTREAM_MODEL` / `DEFAULT_VOICE` | 必填 | 见 `.env.example` | 豆包实时语音上游连接与音色配置 |
| `DASHSCOPE_API_KEY` | 必填 | — | 阿里云百炼 API Key，用于面试中实时打分与面试后 JEV 终评 |
| `JEV_URL` / `JEV_MODEL` | 必填 | 见 `.env.example` | JEV 决策模型接口地址与模型名 |
| `OPENAI_API_KEY` | 必填 | — | 兼容 OpenAI 协议的模型密钥，用于面试出题与面试后建议 Agent |
| `OPENAI_BASE_URL` / `OPENAI_MODEL` | 必填 | 见 `.env.example` | 出题与建议 Agent 的接口地址与默认模型 |
| `LIVE_SCORE_ENABLED` | 可选 | `true` | 是否开启面试期间定时实时打分 |
| `LIVE_SCORE_INTERVAL_SECONDS` | 可选 | `60` | 实时打分周期（秒）；快速演示时可临时调小（如 `15`） |
| `LIVE_SCORE_TIMEOUT_SECONDS` | 可选 | `15` | 单次实时 JEV 打分请求超时（秒） |
| `POST_ADVICE_ENABLED` | 可选 | `true` | 是否开启面试结束后候选人建议 Agent |
| `ADVICE_MODEL` | 可选 | 回退 `OPENAI_MODEL` | 可单独为建议 Agent 指定模型 |
| `DATA_DIR` | 可选 | `./data` | 本地面试档案保存目录 |

### 3. 启动服务

```bash
python3 main_server.py --host 127.0.0.1 --port 8790
```

启动后在浏览器打开 `http://127.0.0.1:8790` 即可使用。

## 使用与验收流程

1. **面试准备**：填写岗位名称、岗位描述（或上传截图）并上传候选人简历，点击 **开始模拟面试**。
2. **面试中实时打分**：语音通话开始并产生候选人回答后，右侧评价面板每 **1 分钟** 自动更新实时五维分、较上次涨跌及趋势折线图（可在 `.env` 中将 `LIVE_SCORE_INTERVAL_SECONDS` 设为 `15` 加速演示）。
3. **面试后终评与建议**：点击结束面试后，系统自动运行 JEV 统一终评并调用建议 Agent，在右侧展示完整得分、分钟级轨迹以及面向候选人的复盘建议与短期行动计划。
4. **历史回放与导出**：点击左上角 **历史记录** 可查看历次面试的 `live_evaluations.jsonl`、完整建议与转写，并可下载包含全量复盘内容的 `summary.md`。

## 常见问题

- **实时打分未显示分数**：若当前分钟内候选人尚未发言或无新增对话，系统会自动跳过打分并在面板提示原因；若 `DASHSCOPE_API_KEY` 未配置或网络异常，右侧会显示降级提示且不影响正常语音通话。
- **建议 Agent 提示不可用**：请检查 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 与 `OPENAI_MODEL`（或 `ADVICE_MODEL`）是否有效。建议 Agent 失败时不会影响 JEV 终评分数展示。
