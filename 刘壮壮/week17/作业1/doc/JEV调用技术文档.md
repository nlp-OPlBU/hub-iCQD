# JEV（千问决策模型）调用技术文档

整理自千问 AI 平台公开文档（查阅日期：2026-12-10）：

- [决策模型 API 参考](https://platform.qianwenai.com/docs/api-reference/decision-model-api)
- [decision-model 模型信息](https://platform.qianwenai.com/docs/models/decision-model-stable)
- [decision-model-preview 模型信息](https://platform.qianwenai.com/docs/models/decision-model-preview)
- [预览版下线通知](https://platform.qianwenai.com/docs/changelog/model-deprecations/decision-model-preview)

作业里的 JEV 指千问平台的**决策模型**。它走 TypeSafe System One 协议：一次请求带上业务状态 `state` 和若干带类型的问题，模型一次前向返回每个问题的判定、概率和置信度，**不生成自由文本**。延迟和费用跟输出长度无关，适合做路由、分流、审核这类结构化判断。

本作业的调用封装在 `jev_router.py`：用 `noul` 判断是否购物相关，用 `choice` 分成售前 / 售后 / 物流 / 退换货。

---

## 1. 接口

| 项 | 值 |
| :--- | :--- |
| 方法 | `POST` |
| 路径 | `/compatible-mode/v1/systemone` |
| 官方服务地址 | `https://maas.qianwenaiapi.com` |
| 完整 URL | `https://maas.qianwenaiapi.com/compatible-mode/v1/systemone` |
| 鉴权 | `Authorization: Bearer $DASHSCOPE_API_KEY` |
| 请求头 | `Content-Type: application/json` |
| 本作业默认地址 | `https://cn-beijing.maas.qianwenaiapi.com/compatible-mode/v1/systemone`（可用环境变量 `JEV_URL` 覆盖） |

必填字段：`model`、`state`、`questions`。

两个模型都不支持流式输出、Function Calling、联网搜索，也不走通用的“结构化输出”参数。返回值本身就是结构化决策结果。

### 1.1 模型

| | `decision-model`（正式版） | `decision-model-preview`（预览版） |
| :--- | :--- | :--- |
| 上下文 / 最大输入 | 268,288 Token | 65,536 Token |
| 最大输出 | 不生成文本 | 0 |
| 图片输入 | 支持（`image` / `images` / `assets`） | 不支持，传入图片字段会被拒绝 |
| 输入价格 | 0.3 元 / 百万 Token | 文档标注限时免费 |
| 限流 | 5,000 RPM，5,000,000 TPM | 1,200 RPM，2,000,000 TPM |
| 状态 | 在售 | **2026-12-14 停止服务** |

`decision-model-preview` 下线后，继续请求该模型名将无法返回结果。官方建议迁到正式版 `decision-model`。文本决策的请求体不用改，把 `model` 换成 `decision-model` 即可；预览版不能传图片字段。

本作业当前默认模型是 `decision-model-preview`（环境变量 `JEV_MODEL`）。

---

## 2. 请求体

```json
{
  "model": "decision-model",
  "state": "待判断的文本，或对象，或数组",
  "questions": {
    "问题id": {
      "type": "choice | noul | score",
      "instructions": "可选，题目说明",
      "criteria": "格式取决于 type"
    }
  }
}
```

### 2.1 `state`

待决策的业务内容，三种写法都可以，对象和数组会被序列化后送进模型：

- 字符串：工单、评论、一句用户问题
- 对象：带字段的业务状态，例如订单号、用户原话、最近对话
- 数组：多轮消息列表

本作业传入的是对象：`user_message`，多轮时再加 `recent_history`。

### 2.2 `questions`

问题表。key 是调用方自己起的问题 id，响应里的 `answers` 用同一个 id 回填。

| 约束 | 值 |
| :--- | :--- |
| 问题数 | 最多 16 个，延迟随问题数接近线性增长 |
| `choice` 选项数 | 1–255，建议备一个 `other` 兜底 |
| `score` 等级数 | 2–255，建议 3–7 级，每级要能分清 |
| `state` 超长 | 直接拒绝，不会截断 |

`instructions` 可省略，也可以是字符串、对象或数组。`criteria` 的形状由 `type` 决定。

#### `choice`：多选一

`criteria` 必填，是「选项名 → 选项描述」。

返回：

- `choice`：选中的选项名
- `probabilities`：每个选项的概率，和为 1
- `confidence`：该答案的置信度

#### `noul`：是非判断

`criteria` 可省略。要写的话只能是 `{"true": "…", "false": "…"}`。

返回 `noul`：P(yes)，`0` 是否，`1` 是是。没有 `confidence` 字段。业务侧用阈值自己切，本作业默认 `SHOPPING_THRESHOLD=0.5`。

#### `score`：有序量表

`criteria` 必填，是从低到高的等级描述数组。等级下标从 0 开始。

返回：

- `score`：等级下标的概率加权期望，可以落在两级之间，例如 `1.43`、`2.25`
- `probabilities`：每个等级下标的概率
- `confidence`：置信度
- `legend`：等级下标 → 等级描述

---

## 3. 响应体

成功时 HTTP 200：

```json
{
  "model": "decision-model",
  "request_id": "7b986c65-b223-9341-b5f0-b988e27ecaac",
  "answers": {
    "department": {
      "type": "choice",
      "choice": "billing",
      "confidence": 0.88,
      "probabilities": { "billing": 0.94, "technical": 0.06 }
    },
    "escalate": { "type": "noul", "noul": 0.99 },
    "severity": {
      "type": "score",
      "score": 2.25,
      "confidence": 0.91,
      "legend": {
        "0": "轻微问题，不影响功能",
        "1": "部分功能受影响，但存在替代方案",
        "2": "核心功能不可用，没有替代方案",
        "3": "造成严重业务或安全影响"
      },
      "probabilities": { "0": 0, "1": 0.01, "2": 0.73, "3": 0.26 }
    }
  },
  "usage": { "input_tokens": 125 },
  "latency_ms": 52.9
}
```

| 字段 | 含义 |
| :--- | :--- |
| `model` | 模型名回显 |
| `request_id` | 排查用的请求 ID |
| `answers.<问题id>` | 与请求中的问题一一对应，`type` 与问题类型相同 |
| `usage.input_tokens` | 输入 Token。没有输出 Token 计量 |
| `latency_ms` | 服务端耗时，毫秒 |

`jev_router.py` 读取的是 `answers.is_shopping.noul`、`answers.category.choice`、`answers.category.confidence`、`answers.category.probabilities`，以及顶层的 `request_id`、`latency_ms`。

---

## 4. 调用示例

### 4.1 本作业的购物路由（HTTP）

与 `jev_router.py` 同一套问题：一次请求同时做购物相关性（`noul`）和四分类（`choice`）。

```bash
curl -sS -X POST "$JEV_URL" \
  -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "decision-model",
    "state": {
      "user_message": "这款羽绒服 175cm 70kg 穿什么尺码？有满减吗？"
    },
    "questions": {
      "is_shopping": {
        "type": "noul",
        "instructions": "判断用户当前提问是否与电商购物场景相关。",
        "criteria": {
          "true": "涉及商品咨询、价格优惠、下单、物流、售后、退换货等购物诉求",
          "false": "闲聊、天气、编程、百科等非购物话题"
        }
      },
      "category": {
        "type": "choice",
        "instructions": "如果属于购物相关提问，判断它最主要归属的购物业务类型。",
        "criteria": {
          "pre_sale": "售前：参数、尺码、库存、优惠、下单前咨询",
          "after_sale": "售后：质量故障、保修、发票",
          "logistics": "物流：发货、快递进度、改址、丢件",
          "return_exchange": "退换货：七天无理由、换货、退款进度",
          "other": "不属于上述四类，或与购物无关"
        }
      }
    }
  }'
```

判定规则（代码里的实现）：

1. `answers.is_shopping.noul >= 0.5`
2. 并且 `answers.category.choice` 落在 `pre_sale` / `after_sale` / `logistics` / `return_exchange`

两条都满足才进入对应领域 Agent，否则直接回复「不知道」。

### 4.2 Python（标准库，与作业客户端同一写法）

```python
import json
import os
from urllib.request import Request, urlopen

body = {
    "model": "decision-model",
    "state": {
        "ticket_id": "T-1001",
        "content": "订单支付后超过 24 小时仍未到账，用户无法继续使用核心服务。",
    },
    "questions": {
        "department": {
            "type": "choice",
            "instructions": "应该由哪个团队处理？",
            "criteria": {
                "billing": "支付、退款和账单问题",
                "technical": "产品故障和集成问题",
            },
        },
        "escalate": {
            "type": "noul",
            "instructions": "是否需要立即通知值班人员？",
        },
        "severity": {
            "type": "score",
            "instructions": "这个问题有多严重？",
            "criteria": [
                "轻微问题，不影响功能",
                "部分功能受影响，但存在替代方案",
                "核心功能不可用，没有替代方案",
                "造成严重业务或安全影响",
            ],
        },
    },
}

request = Request(
    "https://maas.qianwenaiapi.com/compatible-mode/v1/systemone",
    data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {os.environ['DASHSCOPE_API_KEY']}",
        "Content-Type": "application/json",
    },
)
with urlopen(request, timeout=30) as response:
    result = json.load(response)

print(result["answers"]["department"]["choice"])
print(result["answers"]["escalate"]["noul"])
print(result["answers"]["severity"]["score"])
```

### 4.3 DashScope Python SDK

Python SDK 2.0.1 及以上提供 `client.decision.create`。调用失败抛 `DashScopeError`。

```python
import os
import dashscope

client = dashscope.Client(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://maas.qianwenaiapi.com/compatible-mode/v1",
)

result = client.decision.create(
    model="decision-model",
    state={"ticket_id": "T-1001", "content": "订单支付后超过 24 小时仍未到账。"},
    questions={
        "department": {
            "type": "choice",
            "instructions": "应该由哪个团队处理？",
            "criteria": {
                "billing": "支付、退款和账单问题",
                "technical": "产品故障和集成问题",
            },
        },
        "escalate": {"type": "noul", "instructions": "是否需要立即通知值班人员？"},
    },
)

print(result.answers["department"].choice)
print(result.usage.input_tokens, result.latency_ms)
```

Java SDK 2.23.3 及以上提供 `com.alibaba.dashscope.decision`，失败抛 `ApiException`。Java SDK 暂不支持图像输入，图片请走 HTTP。

### 4.4 TypeSafe SDK

```python
import os
from typesafe_sdk import TypeSafeClient

client = TypeSafeClient(
    api_key=os.environ["DASHSCOPE_API_KEY"],
    base_url="https://maas.qianwenaiapi.com/compatible-mode",
)

result = client.system_one(
    model="decision-model",
    state={"ticket_id": "T-1001", "content": "订单支付后超过 24 小时仍未到账。"},
    questions={
        "escalate": {"type": "noul", "instructions": "是否需要立即通知值班人员？"},
    },
)
print(result.answers["escalate"])
```

---

## 5. 图片输入（仅 `decision-model`）

`image`、`images`、`assets` 三者互斥，显式传 `null` 也算出现了该字段。`decision-model-preview` 不能带这三个字段。

| 字段 | 作用域 |
| :--- | :--- |
| `image` | 单张图，所有问题都能看到。对象里的 `type` 可省略 |
| `images` | 非空数组，全部图片对全部问题可见，不能指定某题只看某张 |
| `assets` | `素材ID → 图片对象`。图片不会自动可见，必须被字符串值**完整等于**该 ID 才算引用 |

引用规则：

- 只有字符串值与素材 ID 完全相等才算引用。写在对象的键上、写在句子里、写成 Markdown 图片，都不算。
- 写在 `state` 里的 ID，所有题目共享这张图。
- 写在某题 `instructions` 或 `criteria` 描述里的 ID，只属于该题。一题可以引用多个 ID。
- 每个素材至少被引用一次，否则整请求返回 `ASSET_UNREFERENCED`，不会悄悄丢掉未引用的图。
- 服务端按 `state` → 该题 `instructions` → 各候选描述的顺序处理。对象按键的字典序，数组按元素顺序。图片附在引用文本后面，并带 `Asset "<ID>"` 标签；同一 ID 在同一题里只附加一次。

图片对象：`url` 与 `data_base64` 必须恰好有一个非空。

- `url`：公网 HTTP/HTTPS，或 `data:image/png;base64,...`。跳转逐跳校验，不允许跳到非 HTTP(S)。
- `data_base64`：纯 Base64，不能带 `data:image/...;base64,` 前缀。带前缀会返回 `IMAGE_BASE64_INVALID`。
- `assets` 里 `type` 必填，固定 `"image"`。`image` / `images` 里可以省略。
- 历史字段 `format` 可以带，值会被忽略，实际格式按字节判断。其他未定义字段返回 `INVALID_FIELD`。

容量与格式：

- 每题最多 4 张；同一素材被多题引用时，每题各计一次。
- 每请求最多 16 个图片素材（URL 与 Base64 合计）。URL 或字节相同但 ID 不同，仍然分别计数。超限直接拒绝。
- 只支持能完整解码的单帧 JPEG、PNG、WebP。按实际字节判定，不看后缀和 `Content-Type`。动图、多帧会失败。
- 单图下载预算和整请求期限默认都是 30 秒。任意一张失败，整个请求失败，不返回部分答案。
- 单图字节、像素、请求体大小由部署配置决定，公开文档没有固定上限。

`image` / `images` 还不是 `client.decision.create` 的具名参数。DashScope Python SDK 2.1.0 及以上用 `extra_body` 透传：

```python
result = client.decision.create(
    model="decision-model",
    state="请看图片内容做判断。",
    questions={
        "animal": {
            "type": "choice",
            "instructions": "图中有什么？",
            "criteria": {"dog": "狗", "cat": "猫", "other": "其他"},
        }
    },
    extra_body={
        "image": {
            "url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/dog_and_girl.jpeg"
        }
    },
)
```

按题绑定示例（`assets`）：把素材 ID 写成 `instructions` 里某个字符串字段的值。

```json
{
  "model": "decision-model",
  "state": "审核上传的照片。",
  "assets": {
    "animal_photo": {
      "type": "image",
      "url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/dog_and_girl.jpeg"
    }
  },
  "questions": {
    "animal": {
      "type": "choice",
      "instructions": {"question": "照片中有什么动物？", "photo": "animal_photo"},
      "criteria": {"dog": "狗", "cat": "猫", "other": "其他或无法判断"}
    }
  }
}
```

这里 `"animal_photo"` 与素材 ID 完全相等，所以只有 `animal` 这道题能看到这张图。`state` 里没有这个 ID，不会共享给其他问题。

---

## 6. 错误

图片相关错误带 `error_code`。`details.field` 是指向出错字段的 JSON Pointer，`details.stage` 是失败阶段。协议或取值非法用 `InvalidParameter`，容量超限用 `ValidationError`。

```json
{
  "code": "InvalidParameter",
  "error_code": "ASSET_UNREFERENCED",
  "message": "<400> InternalError.Algo.InvalidParameter: [ASSET_UNREFERENCED] Asset tracking_page has no matching full-string reference.",
  "details": {
    "stage": "references",
    "asset_id": "tracking_page",
    "field": "/assets/tracking_page"
  },
  "request_id": "0cd8d01b-a8c2-4ceb-9f11-f8dbc6a31d6b"
}
```

| `error_code` | HTTP / `code` | 阶段 | 触发条件 |
| :--- | :--- | :--- | :--- |
| `MEDIA_FIELDS_CONFLICT` | 400 / `InvalidParameter` | `schema` | 同时出现多个媒体字段（含 `null`） |
| `MEDIA_FIELD_INVALID` | 400 / `InvalidParameter` | `schema` | `image` 不是对象，或 `images` 不是非空数组 |
| `ASSET_ID_INVALID` | 400 / `InvalidParameter` | `schema` | ID 为空或只有空白 |
| `IMAGE_TYPE_INVALID` | 400 / `InvalidParameter` | `schema` | 缺少 `type`，或取值不是 `image` |
| `IMAGE_SOURCE_INVALID` | 400 / `InvalidParameter` | `schema` | `url` 与 `data_base64` 不是恰好一个非空 |
| `IMAGE_URL_INVALID` | 400 / `InvalidParameter` | `schema` | URL 协议或 Data URL 非法 |
| `INVALID_FIELD` | 400 / `InvalidParameter` | `schema` | 图片对象含未定义字段（`format` 除外） |
| `ASSET_UNREFERENCED` | 400 / `InvalidParameter` | `references` | 素材没有任何完全匹配的字符串引用 |
| `IMAGE_NOT_SUPPORTED` | 400 / `InvalidParameter` | `limits` | 当前部署未开图片能力 |
| `IMAGE_COUNT_EXCEEDED` | 400 / `ValidationError` | `limits` | 单题超过 4 张图 |
| `IMAGE_REQUEST_COUNT_EXCEEDED` | 400 / `ValidationError` | `limits` | 请求超过 16 个图片素材 |
| `IMAGE_BASE64_INVALID` | 400 / `InvalidParameter` | `decode` | 不是严格的纯 Base64 |
| `IMAGE_EMPTY_DATA` | 400 / `InvalidParameter` | `decode` | 图片数据为空 |
| `IMAGE_FORMAT_UNSUPPORTED` | 400 / `InvalidParameter` | `decode` | 实际格式不是 JPEG、PNG、WebP |
| `IMAGE_MULTIFRAME_UNSUPPORTED` | 400 / `InvalidParameter` | `decode` | 动图或多帧 |
| `IMAGE_DECODE_FAILED` | 400 / `InvalidParameter` | `decode` | 无法完整解码 |
| `IMAGE_PIXELS_EXCEEDED` | 400 / `ValidationError` | `decode` | 像素超过部署上限 |
| `IMAGE_URL_UNAVAILABLE` | 400 / `InvalidParameter` | `download` | 图片 URL 返回非 2xx |
| `IMAGE_HOST_NOT_FOUND` | 400 / `InvalidParameter` | `download` | 图片主机无法解析 |
| `IMAGE_BYTES_EXCEEDED` | 400 / `ValidationError` | `download` | 字节数超过部署上限 |
| `IMAGE_DOWNLOAD_TIMEOUT` | 400 / `InvalidParameter` | `download` | 单图下载超过预算（默认 30 秒），可重试 |
| `IMAGE_UPSTREAM_UNAVAILABLE` | 503 / `ServiceUnavailable` | `download` | 图片源站不可用，可重试 |
| `REQUEST_TIMEOUT` | 500 / `ResponseTimeout` | `request` | 整个请求超过期限（默认 30 秒），可重试 |

通用错误码见 [错误信息](https://platform.qianwenai.com/docs/api-reference/preparation/error-messages)。本作业里 HTTP 401 / `invalid_api_key` 表示 `DASHSCOPE_API_KEY` 无效或未开通对应模型。

---

## 7. 和本作业代码的对应关系

| 文档概念 | 代码位置 |
| :--- | :--- |
| URL、模型名、购物阈值、超时 | `config.py` 的 `JEV_URL`、`JEV_MODEL`、`SHOPPING_THRESHOLD`、`JEV_TIMEOUT_SECONDS` |
| 请求体与响应解析 | `jev_router.py` 的 `JEVShoppingRouter.route` |
| `noul < 0.5` 或 `category == other` 时回复「不知道」 | `chatbot.py` |
| 四类 Agent | `agents.py` |

设计层面的路由图和判定表见 [核心流程设计.md](./核心流程设计.md)。
