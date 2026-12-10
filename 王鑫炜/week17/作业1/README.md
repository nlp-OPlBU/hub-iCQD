# 作业 1 · 云端 Jev 购物客服机器人

`shopping_bot.py` 把当前问题和最近三轮购物对话发到千问 AI 平台的 `decision-model`。Jev 用一次 `choice` 返回五个标签中的一个。Python 根据标签调用售前、售后、物流或退换货 Agent，分别使用不同的服务指引。非购物分支直接返回「不知道」。

## 运行

在本目录使用 Python 3.9 或更新版本。把 `.env.example` 复制为 `.env`，填写千问 AI 平台按量计费的 `DASHSCOPE_API_KEY`。如果 Jev 和对话模型使用不同的账号配置，还要填写 `SHOP_CHAT_API_KEY`。百炼工作空间用户可按所在地域和空间修改 `JEV_URL`、`SHOP_CHAT_URL` 和模型名。

```bash
cp .env.example .env
# 在 .env 填好密钥后执行
set -a
source ./.env
set +a
python3 shopping_bot.py --show-intent
```

用 `/exit` 退出。日常使用可以省略 `--show-intent`。Agent 提供流程指引，遇到需要商品、订单或运单数据的问题会请用户补充信息。

## 验收

五类示例已用千问云端接口实测。四类购物问题均命中对应 Agent，非购物问题返回「不知道」。

| 输入示例 | 预期标签 |
| --- | --- |
| 这款鞋有 42 码吗？ | `pre_sale` |
| 上月买的吹风机坏了，可以怎么保修？ | `after_sale` |
| 快递显示签收，但我没有收到。 | `logistics` |
| 快递没到，我想申请退款。 | `return_exchange` |
| 二分查找为什么是对数时间？ | `non_shopping`，回复「不知道」 |

「查快递」和「申请退款」都可能提到包裹，分类取用户希望办理的事项。鉴权失败、超时和无效返回会显示服务错误。

```bash
python3 -m unittest discover -s tests -v
```

测试替换模型的 HTTP 响应，验证五条分支、Agent 提示词、上下文和服务异常。

[千问决策模型 API](https://platform.qianwenai.com/docs/api-reference/decision-model-api) · [千问对话 API](https://platform.qianwenai.com/docs/api-reference/chat/openai-chat) · [百炼地域端点](https://www.alibabacloud.com/help/zh/model-studio/decision-model-api)
