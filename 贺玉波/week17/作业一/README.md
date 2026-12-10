# week17 作业一 · 基于 jev 决策模型的购物对话机器人

用千问AI平台的 `decision-model`（jev）做**判类**，用 DeepSeek 做**回复**，八类购物问题各配一个独立 Agent。

jev 只做一次前向，同时回答两个 typed 问题（是否购物 + 属于哪一类），不生成文本；因此路由延迟稳定在几十毫秒，与回答长度无关。

八类：售前咨询、优惠促销、支付发票、物流配送、售后支持、退换货、账户会员、投诉建议。作业要求的前四类（售前/售后/物流/退换货）完整保留，后四类是在同一套框架上扩展的，用来验证分类粒度变细后链路是否还成立。

## 一、需求与实现对照

| 作业要求 | 实现方式 | 代码位置 |
| --- | --- | --- |
| 非购物提问回答「不知道」 | jev `noul` 问题 `is_shopping`，概率低于阈值直接拒答 | `shop_bot/router.py` |
| 购物提问分类 | jev `choice` 问题 `category`，与上一问在同一次请求里返回，8 选 1 | `shop_bot/jev.py` |
| 每类单独 Agent 回复 | 八个 Agent，各自 prompt + 工具白名单 | `shop_bot/agents/` |

## 二、链路

```
用户输入
  │
  ├─ JevRouter：POST /compatible-mode/v1/systemone
  │    questions = { is_shopping: noul, category: choice }
  │
  ├─ is_shopping < 0.50 ──────────────► 拒答「我不知道」
  ├─ category 置信度 < 0.55 ──────────► 澄清一次（第二次按最高概率类目兜住）
  └─ 否则 ────────────────────────────► 对应 Agent
                                          │
                                          ├─ tool-calling 循环（≤3 轮）
                                          ├─ 工具读本地 mock 数据（价格/订单/轨迹/政策）
                                          └─ 回复 + 决策轨迹回传前端
```

关键取舍：

- **判类与生成分离**。jev 出概率，路由规则出结论，LLM 只负责组织语言和调工具；路由结果可解释、可回溯。
- **两处兜底，不静默**。jev 不可用时切关键词规则，并在 `decision.source` 与前端标注「规则兜底」；回复模型不可用时保留路由结论，只说明回答服务异常。
- **工具白名单**。售前 Agent 碰不到订单工具，退换货 Agent 必须走资格校验，避免跨类乱查、随口承诺。

## 三、jev 调用

```json
{
  "model": "decision-model",
  "state": { "content": "耳机签收 9 天了还能退吗", "history": [ ... ], "channel": "ecommerce_qa_bot" },
  "questions": {
    "is_shopping": { "type": "noul", "instructions": "是否与购物相关……" },
    "category": {
      "type": "choice",
      "instructions": "属于哪个环节？只选一个最贴近的。",
      "criteria": {
        "presale": "购买前商品咨询：选型、参数、库存、单价",
        "promotion": "优惠规则：券、满减、学生价、大促、以旧换新",
        "payment": "支付与发票：支付失败、重复扣款、开票",
        "logistics": "配送：发货、轨迹、时效、改地址、签收异常",
        "aftersale": "购买后使用：故障、安装、保修、维修",
        "returns": "退货、换货、退款、价保",
        "account": "账户与会员：登录、验证码、地址簿、等级、积分",
        "complaint": "投诉与建议：服务态度、体验不满、举报、产品建议"
      }
    }
  }
}
```

工程细节：

- **端点探测**：官方文档出现过三个域名，`python run.py --probe` 会依次尝试 `cn-beijing.maas.qianwenaiapi.com`、`maas.qianwenaiapi.com`、`trial.cn-beijing.maas.aliyuncs.com`，每种再试 `Bearer` 与裸 key 两种鉴权，成功即固定。
- **模型名兼容**：`decision-model` 与 `decision-model-preview` 两者都出现在文档里，400/404 时自动换另一个重试。
- **重试与熔断**：429/5xx 退避重试 2 次；连续失败 2 次后 60 秒内直接走规则，避免每条消息都等一次超时。
- **会话上下文**：最近 6 条消息随 `state.history` 传给 jev，能处理"那这个能退吗"这类省略式追问。

## 四、四类 Agent

| Agent | 职责 | 工具 |
| --- | --- | --- |
| 售前 | 推荐、参数对比、库存 | `search_products` `get_product` |
| 优惠 | 券、满减、叠加、实付价 | `quote_price` `get_promotions` `get_coupons` `get_product` |
| 支付发票 | 扣款异常、开票 | `get_order` `get_payments` `request_invoice` `get_service_policy` |
| 物流 | 轨迹、时效、改地址、签收异常 | `track_shipment` `get_order` `update_address` |
| 售后 | 故障排查、保修、安装、工单 | `get_order` `get_product` `get_warranty` `create_ticket` |
| 退换货 | 资格判定、政策解释、发起退货 | `get_order` `get_product` `check_return_eligibility` `create_return` `get_return_policy` |
| 账户会员 | 登录、地址簿、等级、积分 | `get_account` `list_addresses` `get_coupons` |
| 投诉建议 | 受理、时效、升级 | `get_order` `create_complaint` `get_service_policy` |

八个 Agent 共用 `BaseAgent` 的 tool-calling 循环，差异只有 system prompt 与工具白名单；prompt 里硬约束「金额、单号、时效、政策条款只能来自工具返回」。

扩展类目时有两条硬要求，否则多分类只会带来更多错分：

- **边界写进 criteria**。例如「优惠」只管规则本身，「售前」只管商品与单价；「支付」包含发票，「投诉」不接售后故障。
- **每类都有自己的事实工具**。优惠类靠 `quote_price` 算实付价（不让模型心算），支付类靠 `get_payments` 查流水，账户类靠 `get_account`，投诉类靠 `create_complaint` 出单号。

退换货规则（`data/policies.json` + `shop_bot/tools.py`）：

- R1 签收次日起 7 天无理由；R2 15 天质量问题免费退换；R3 耳机/键盘拆封后不支持无理由；R4 退款时效；R5 签收 15 天内价保。
- `create_return` 内部会再跑一次资格校验，Agent 不能绕过规则直接开退货单。

## 五、目录

```
作业一/
├── run.py                  # CLI / 探测 / 启动 Web
├── shop_bot/
│   ├── config.py           # .env 加载、阈值、模型名
│   ├── jev.py              # decision-model 客户端：请求/解析/重试/探测
│   ├── router.py           # 拒答 / 澄清 / 路由 + 关键词兜底
│   ├── llm.py              # DeepSeek（OpenAI 兼容）客户端
│   ├── tools.py            # 工具实现 + 白名单注册表
│   ├── store.py            # 本地数据加载（订单日期按「距今天数」计算）
│   ├── session.py          # 多轮上下文
│   ├── chat.py             # 编排（CLI 与 API 共用）
│   ├── api.py              # FastAPI：/api/chat、/api/health、/api/reset
│   └── agents/             # base + 八类 Agent
├── web/index.html          # 紧凑双栏：左侧对话，右侧 jev 决策面板
├── data/                   # 商品、优惠、订单、物流、支付、账户、政策
└── tests/test_router.py    # 19 个离线用例，不访问外部服务
```

## 六、运行

```bash
cd 作业一
pip install -r requirements.txt

# 1) 在 .env 中填 DASHSCOPE_API_KEY（jev 必需）；DEEPSEEK_API_KEY 已预填
# 2) 先探测接入域名
python run.py --probe

# 3) 命令行对话
python run.py
python run.py --ask "耳机签收 9 天了还能退吗"

# 4) Web UI
python run.py --serve --port 8000   # 打开 http://127.0.0.1:8000
```

没有 jev key 时：

```bash
python run.py --mock-router --ask "我的快递到哪了，订单号 O2026112800001"
```

此时 `decision.source = "rule"`，前端与 CLI 都会标注「规则兜底」，不会伪装成 jev 结果。

## 七、验证

### 7.1 单元测试

```bash
python -m unittest discover -s tests -v   # 19 passed
```

覆盖：拒答、正常路由、低置信澄清、二次澄清兜底、jev 异常降级、官方响应解析、新增四类（优惠/支付/账户/投诉）的规则兜底、报价计算、退换货窗口/品类例外/质量问题、工具白名单、编排层不误调 Agent。

### 7.2 端到端样例（真实 DeepSeek 回复，规则兜底路由）

```text
[rule] 路由 → 物流配送
运单 SF1234567890（顺丰速运）目前状态为运输中：今天 12 月 9 日已在北京海淀进入派送中，
轨迹显示预计今日送达，请留意派件员电话。          工具：track_shipment

[rule] 路由 → 退换货
按无理由退货已经不行了：订单 O2026112300002 签收 9 天，超过 R1 规定的 7 天窗口；
而且 R3 明确耳机拆封后不支持七天无理由。如果存在性能故障，可以按 R2 走质量退换。
                                                  工具：check_return_eligibility、get_return_policy

[rule] 路由 → 支付发票
已确认：该订单有两条各 1499 元的成功扣款流水，合计 2998 元，属于疑似重复扣款
（核查单号 FN20261205，已提交财务核实）。重复款项按原路退回，一般 1-7 个工作日。
                                                  工具：get_order、get_payments

[rule] 拒答 → 未分类
我不知道。我只能回答购物相关的问题，比如商品咨询、优惠活动、支付发票、物流进度、
售后维修、退换货、账户会员或投诉建议。
```

## 八、已知限制

1. **jev key 未配置时看不到真实概率**。当前 `.env` 里 `DASHSCOPE_API_KEY` 为空，所有演示都走规则兜底；填好后无需改代码。
2. **规则兜底只是可用性保障**，不是分类质量指标。类目扩到 8 类后，关键词规则更容易在相邻类目（售前/优惠、售后/投诉）之间误分；真实效果以 jev 的概率与置信度为准。
3. **数据是本地 mock**。商品、订单、物流、支付、账户、政策为演示数据，订单日期用「距今天数」表达，任何日期运行结论一致；接真实电商 API 只需替换 `shop_bot/tools.py` 的实现，Agent 与路由不用动。
4. **澄清只追问一次**。第二次仍低置信就按最高概率类目路由，避免无限追问；如果要做成多轮澄清，扩展 `Session.clarify_count` 即可。
5. **无鉴权、无持久化**。会话存在进程内存，重启即清空；`/api/chat` 未做限流，仅用于本地演示。
6. 本次未执行任何 git 操作。
