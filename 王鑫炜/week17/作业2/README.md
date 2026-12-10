# 作业 2 · 实时面试机器人

基于第 17 周课程项目 `voice-realtime-interview-agent.zip`。豆包 Seeduplex 继续负责实时语音。Jev 提供通话阶段分和挂断后的逐题总评，建议 Agent 根据本场回答给出练习动作。

## 运行

使用 Python 3.12。在本目录执行以下命令，再填写 `.env`。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

| 配置 | 用途 |
| --- | --- |
| `DOUBAO_API_KEY` | 实时语音连接 |
| `DASHSCOPE_API_KEY`、`JEV_URL`、`JEV_MODEL` | Jev 阶段分和总评 |
| `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL` | 生成面试计划和复盘建议，模板默认使用千问 |

如果 Jev 和对话模型都使用同一个千问账户，可以在两处填写同一把密钥。

```bash
python main_server.py
```

打开 [本地面试页](http://127.0.0.1:8790/voice-interview/)，填写岗位，上传一份用于练习的简历，允许浏览器使用麦克风后开始面试。

## 每分钟评分

`session.created` 启动服务端独立计时线程，按第 60、120、180 秒取已完成的转写。阶段评分依据截至该时点的累计回答。Jev 的五级期望分以 `score × 25` 换算为百分制。没有新增可评分的回答会显示「无新增候选人转写」，请求失败会显示「评分暂不可用」。

阶段记录写入会话目录中的 `minute_scores.jsonl` 并通过 SSE 推送到通话页。挂断时结束计时，已发出的评分请求如果迟到，丢弃结果。阶段分也可随最终报告查看。

## 结束后建议

挂断后页面请求 `/api/extract`。服务端先生成并保存原有 Jev 报告，再用独立的建议 Agent 读取岗位、完整转写和逐题结果。每条建议包含候选人的原话、改进点和具体练习。程序核对引文确实来自候选人，再写入 `report.json` 和 `summary.md`。成功生成的建议随报告缓存，生成失败时评分报告仍可查看。

## 验收

用一段合成转写实测了云端阶段分和建议 Agent。Jev 返回 49.1 分，建议 Agent 返回 3 条能在原话中核对引用的建议。真实麦克风通话需使用自己的豆包配置。

通话需持续且保持活跃。可以先将 `MINUTE_SCORE_INTERVAL_SECONDS` 临时改成 `5`，检查阶段分和停止行为，再改回 `60` 展示正式效果。正常通话 2 分 05 秒应触发两次阶段评分，最后 5 秒的转写仍会进入总评。

```bash
python -m pip install httpx
python -m unittest discover -s tests -v
```

集成测试使用模拟上游事件和模型响应，经过真实的会话 API、SSE、归档、总评和历史详情入口。它也覆盖评分请求跨越挂断、建议失败后重试、重复读取报告时复用已生成建议。
