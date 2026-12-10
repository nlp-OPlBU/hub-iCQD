> ## Documentation Index
> Fetch the complete documentation index at: https://platform.qianwenai.com/docs/llms.txt
> Use this file to discover all available pages before exploring further.

# 决策模型 API 参考

> 调用 POST /compatible-mode/v1/systemone 接口使用千问AI平台决策模型（decision-model / decision-model-preview），一次前向返回分类、评分、是非判断及其概率分布与置信度，不生成文本。

## 前提条件

已创建 API Key 并配置为环境变量 `DASHSCOPE_API_KEY`。配置方法请参见[配置 API Key 到环境变量](/api-reference/preparation/export-api-key-env)。

## 请求说明

<strong>协议</strong>：TypeSafe System One（`POST /compatible-mode/v1/systemone`）

一次请求携带业务 `state` 与若干 typed 问题（`choice` / `noul` / `score`），模型一次前向返回每个问题的判定结果与概率分布，其中 `choice` 与 `score` 额外返回置信度，**不生成文本**，因此延迟与成本与输出长度无关。

<Note>
  `decision-model` 与 `decision-model-preview` 均不支持流式输出、Function Calling、联网搜索和结构化输出。模型输出为结构化决策结果（概率分布与置信度），不生成文本。
</Note>

`decision-model` 与 `decision-model-preview` 的模型能力、上下文与价格，详见 [decision-model 模型信息](/models/decision-model-stable) 和 [decision-model-preview 模型信息](/models/decision-model-preview)。

DashScope SDK 已支持决策模型：Python SDK 2.0.1 及以上版本提供 `client.decision.create` 接口，Java SDK 2.23.3 及以上版本提供 `com.alibaba.dashscope.decision` 包。图像输入可通过 HTTP 调用，也可使用 DashScope Python SDK 2.1.0 及以上版本经 `extra_body` 透传 `image`/`images`/`assets`（尚未成为 `client.decision.create` 的具名参数）；DashScope Java SDK 暂不支持图像输入，请使用 HTTP 调用。调用失败时，Python SDK 抛出 `DashScopeError` 异常，Java SDK 抛出 `ApiException`。

## OpenAPI

````yaml post /compatible-mode/v1/systemone
openapi: 3.1.0
info:
  title: 决策模型 API
  description: 调用 POST /compatible-mode/v1/systemone 接口使用千问AI平台决策模型（decision-model / decision-model-preview），一次前向完成分类、是非判断与评分，并返回概率分布与置信度，不生成文本。适用于工单分流、内容审核、智能体路由与结果校验等高频结构化决策场景。
  version: 1.0.0
servers:
  - url: https://maas.qianwenaiapi.com
    description: 中国
security:
  - BearerAuth: []
paths:
  /compatible-mode/v1/systemone:
    post:
      summary: 决策模型推理
      description: |-
        一次请求携带业务 `state` 与若干 typed 问题（`choice` / `noul` / `score`），模型一次前向返回每个问题的判定结果与概率分布，其中 `choice` 与 `score` 额外返回置信度，**不生成文本**，因此延迟与成本与输出长度无关。

        **接口限制与建议**

        - 问题数上限 16（延迟随问题数近线性增长）。
        - `choice` 选项 ≤ 255。
        - `score` 等级 2–255（建议 3–7 级）。
        - 上下文上限 `decision-model` 为 268,288 Token；`decision-model-preview` 为 65,536 Token，超长 `state` 会被拒绝。

        **图片输入**

        - 图片输入用于正式版 `decision-model`。`image`、`images`、`assets` 三者互斥，最多出现一个（显式 `null` 也算出现）。
        - `image` / `images` 中的图片对全部问题可见；`assets` 按 asset ID 被引用的位置决定作用域：`state` 中引用的共享给全部题目，某题 `instructions` / `criteria` 中引用的只属于该题。每个 asset 至少被引用一次，否则返回 `ASSET_UNREFERENCED`。
        - 每题最多 4 张图，每请求最多 16 个图片 asset（URL 与 Base64 合计，不同 ID 不去重）。仅支持可完整解码的单帧 JPEG、PNG、WebP，格式按实际字节判定；单图下载预算与整请求期限默认均为 30 秒，任一图片失败则整个请求失败。
        - 图像输入可通过 HTTP 调用，也可使用 DashScope Python SDK 2.1.0 及以上经 `extra_body` 透传 `image` / `images` / `assets`（尚未成为 `client.decision.create` 的具名参数）；DashScope Java SDK 暂不支持图像输入。
      operationId: decisionModelSystemOne
      tags:
        - 决策模型
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: "#/components/schemas/DecisionModelRequest"
      responses:
        "200":
          description: 成功返回决策结果
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/DecisionModelResponse"
              examples:
                工单分流示例:
                  value:
                    model: decision-model
                    request_id: 7b986c65-b223-9341-b5f0-b988e27ecaac
                    answers:
                      department:
                        type: choice
                        choice: billing
                        confidence: 0.88
                        probabilities:
                          billing: 0.94
                          technical: 0.06
                      escalate:
                        type: noul
                        noul: 0.99
                      severity:
                        type: score
                        score: 2.25
                        confidence: 0.91
                        legend:
                          "0": 轻微问题，不影响功能
                          "1": 部分功能受影响，但存在替代方案
                          "2": 核心功能不可用，没有替代方案
                          "3": 造成严重业务或安全影响
                        probabilities:
                          "0": 0
                          "1": 0.01
                          "2": 0.73
                          "3": 0.26
                    usage:
                      input_tokens: 125
                    latency_ms: 52.9
                售后工单双截图示例:
                  value:
                    model: decision-model
                    request_id: 15a284ab-4d04-91e2-9f09-76491dae8008
                    answers:
                      order_status:
                        type: choice
                        choice: pending_delivery
                        confidence: 0.9999901652336121
                        probabilities:
                          pending_payment: 3.6634898492593493e-7
                          pending_delivery: 0.9999921321868896
                          completed: 0.0000033668684409349225
                          refunded: 4.810578957403777e-8
                          other: 0.000004223978066875134
                      signed:
                        type: noul
                        noul: 0.00005330973363015801
                      payout_risk:
                        type: score
                        score: 2.8109508976340294
                        confidence: 0.810950911603868
                        legend:
                          "0": 证据一致，可自动放款
                          "1": 证据基本一致，建议抽查
                          "2": 证据不足，需人工复核
                          "3": 证据与诉求矛盾，应拒绝放款
                        probabilities:
                          "0": 0.011254648678004742
                          "1": 0.037222571671009064
                          "2": 0.08083999902009964
                          "3": 0.8706827759742737
                    usage:
                      input_tokens: 3011
                    latency_ms: 574.7
        "400":
          description: 请求参数错误。图片相关参数错误返回 HTTP 400（源站不可用与请求超时除外），响应包含 `error_code`、定位字段的 JSON Pointer `details.field` 和失败阶段 `details.stage`；协议或取值非法使用 `InvalidParameter`，容量超限使用 `ValidationError`。常见 `error_code`：`MEDIA_FIELDS_CONFLICT`、`MEDIA_FIELD_INVALID`、`ASSET_ID_INVALID`、`IMAGE_TYPE_INVALID`、`IMAGE_SOURCE_INVALID`、`IMAGE_URL_INVALID`、`INVALID_FIELD`、`ASSET_UNREFERENCED`、`IMAGE_NOT_SUPPORTED`、`IMAGE_COUNT_EXCEEDED`、`IMAGE_REQUEST_COUNT_EXCEEDED`、`IMAGE_BASE64_INVALID`、`IMAGE_EMPTY_DATA`、`IMAGE_FORMAT_UNSUPPORTED`、`IMAGE_MULTIFRAME_UNSUPPORTED`、`IMAGE_DECODE_FAILED`、`IMAGE_PIXELS_EXCEEDED`、`IMAGE_URL_UNAVAILABLE`、`IMAGE_HOST_NOT_FOUND`、`IMAGE_BYTES_EXCEEDED`、`IMAGE_DOWNLOAD_TIMEOUT`；`IMAGE_UPSTREAM_UNAVAILABLE` 返回 HTTP 503 / `ServiceUnavailable`，`REQUEST_TIMEOUT` 返回 HTTP 500 / `ResponseTimeout`。
      x-codeSamples:
        - lang: curl
          label: 图像输入（图片 URL）
          source: |-
            curl -sS -X POST https://maas.qianwenaiapi.com/compatible-mode/v1/systemone \
              -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
              -H 'Content-Type: application/json' \
              -d '{
                "model": "decision-model",
                "state": "请看图片内容做判断。",
                "image": {"url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/dog_and_girl.jpeg"},
                "questions": {
                  "animal": {
                    "type": "choice",
                    "instructions": "图中有什么？",
                    "criteria": {"dog": "狗", "cat": "猫", "other": "其他"}
                  }
                }
              }'
        - lang: python
          label: 图像输入（Base64）
          source: |-
            import base64
            import json
            import os
            import urllib.request

            with open("/path/to/screenshot.png", "rb") as image_file:
                img_b64 = base64.b64encode(image_file.read()).decode()

            body = {
                "model": "decision-model",
                "state": "请根据工单截图判断用户遇到的问题。",
                "image": {"url": f"data:image/png;base64,{img_b64}"},
                "questions": {
                    "error_code": {
                        "type": "choice",
                        "instructions": "截图中显示的错误码是什么？",
                        "criteria": {"E-7788": "磁盘空间不足", "500": "HTTP 500", "other": "其他或未出现"},
                    },
                    "escalate": {"type": "noul", "instructions": "是否需要立即通知值班人员？"},
                    "severity": {
                        "type": "score",
                        "instructions": "问题严重程度？",
                        "criteria": ["轻微", "部分功能受影响", "核心功能不可用", "严重业务/安全影响"],
                    },
                },
            }
            request = urllib.request.Request(
                "https://maas.qianwenaiapi.com/compatible-mode/v1/systemone",
                data=json.dumps(body).encode(),
                headers={
                    "Authorization": f"Bearer {os.environ['DASHSCOPE_API_KEY']}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(request) as response:
                print(json.dumps(json.load(response), ensure_ascii=False, indent=2))
        - lang: python
          label: 图像输入（DashScope Python SDK）
          source: |-
            import os

            import dashscope

            # 若没有将 API Key 配置到环境变量中，请将下行替换为自己的 API Key：api_key="sk-xxx"
            client = dashscope.Client(
              api_key=os.getenv("DASHSCOPE_API_KEY"),
              base_url="https://maas.qianwenaiapi.com/compatible-mode/v1",
            )

            # image/images 尚未成为 create 的具名参数，经 extra_body 透传后与 state、questions 一并进入请求体
            result = client.decision.create(
              model="decision-model",
              state="请看图片内容做判断。",
              questions={
                "animal": {"type": "choice", "instructions": "图中有什么？",
                           "criteria": {"dog": "狗", "cat": "猫", "other": "其他"}},
              },
              # 本地图片可先转成 Base64 Data URL 再传入（格式见上方 Base64 示例）；多图改为 images: [{"url": ...}, ...]
              extra_body={"image": {"url": "https://dashscope.oss-cn-beijing.aliyuncs.com/images/dog_and_girl.jpeg"}},
            )

            print(result.answers["animal"].choice)
            print(result.usage.input_tokens, result.latency_ms)
        - lang: python
          label: 图像输入（assets 按题绑定）
          source: |-
            import json
            import os
            import urllib.request

            ORDER_IMAGE_URL = "https://g-adoc.alcasset.com/media/maas_docs/sfm-cn/zh/images/6a4b3c2d1e0f96b6.png"
            TRACKING_IMAGE_URL = "https://g-adoc.alcasset.com/media/maas_docs/sfm-cn/zh/images/6a4b3c2d1e0f96b5.png"

            body = {
              "model": "decision-model",
              "state": {
                "ticket_id": "AS-20261203-0417",
                "customer_claim": "用户称商品已签收但订单仍显示待收货，要求核实并放款。",
                "evidence": "两张截图由用户在工单中上传，各题已绑定对应截图。",
              },
              "assets": {
                "order_page": {"type": "image", "url": ORDER_IMAGE_URL},
                "tracking_page": {"type": "image", "url": TRACKING_IMAGE_URL},
              },
              "questions": {
                "order_status": {
                  "type": "choice",
                  "instructions": {
                    "question": "这张订单截图中的订单状态是什么？",
                    "screenshot": "order_page",
                  },
                  "criteria": {
                    "pending_payment": "待付款",
                    "pending_delivery": "待收货",
                    "completed": "已完成",
                    "refunded": "已退款",
                    "other": "其他或无法判断",
                  },
                },
                "signed": {
                  "type": "noul",
                  "instructions": {
                    "question": "这张物流截图是否显示包裹已签收？",
                    "screenshot": "tracking_page",
                  },
                  "criteria": {"true": "已签收", "false": "未签收或无签收记录"},
                },
                "payout_risk": {
                  "type": "score",
                  "instructions": {
                    "question": "结合这两张截图，用户诉求与证据是否一致？",
                    "order": "order_page",
                    "tracking": "tracking_page",
                  },
                  "criteria": [
                    "证据一致，可自动放款",
                    "证据基本一致，建议抽查",
                    "证据不足，需人工复核",
                    "证据与诉求矛盾，应拒绝放款",
                  ],
                },
              },
            }

            request = urllib.request.Request(
              "https://maas.qianwenaiapi.com/compatible-mode/v1/systemone",
              data=json.dumps(body).encode(),
              headers={
                "Authorization": f"Bearer {os.environ['DASHSCOPE_API_KEY']}",
                "Content-Type": "application/json",
              },
            )
            with urllib.request.urlopen(request) as response:
              result = json.load(response)

            print(result["answers"]["order_status"]["choice"])
            print(result["answers"]["signed"]["noul"])
            print(result["answers"]["payout_risk"]["score"])
            print(result["usage"]["input_tokens"], result["latency_ms"])
        - lang: curl
          label: cURL
          source: |-
            curl -sS -X POST https://maas.qianwenaiapi.com/compatible-mode/v1/systemone \
              -H "Authorization: Bearer $DASHSCOPE_API_KEY" \
              -H 'Content-Type: application/json' \
              -d '{
                "model": "decision-model",
                "state": {"ticket_id": "T-1001", "content": "订单支付后超过 24 小时仍未到账，用户无法继续使用核心服务，要求立即处理。"},
                "questions": {
                  "department": {"type": "choice", "instructions": "应该由哪个团队处理？",
                                 "criteria": {"billing": "支付、退款和账单问题", "technical": "产品故障和集成问题"}},
                  "escalate":   {"type": "noul",  "instructions": "是否需要立即通知值班人员？"},
                  "severity":   {"type": "score", "instructions": "这个问题有多严重？",
                                 "criteria": ["轻微问题，不影响功能", "部分功能受影响，但存在替代方案",
                                              "核心功能不可用，没有替代方案", "造成严重业务或安全影响"]}
                }
              }'
        - lang: python
          label: Python
          source: |-
            import os
            from typesafe_sdk import TypeSafeClient

            client = TypeSafeClient(
                api_key=os.environ["DASHSCOPE_API_KEY"],
                base_url="https://maas.qianwenaiapi.com/compatible-mode",
            )

            result = client.system_one(
                model="decision-model",
                state={"ticket_id": "T-1001", "content": "订单支付后超过 24 小时仍未到账，用户无法继续使用核心服务。"},
                questions={
                    "department": {"type": "choice", "instructions": "应该由哪个团队处理？",
                                   "criteria": {"billing": "支付、退款和账单问题", "technical": "产品故障和集成问题"}},
                    "escalate": {"type": "noul", "instructions": "是否需要立即通知值班人员？"},
                    "severity": {"type": "score", "instructions": "这个问题有多严重？",
                                 "criteria": ["轻微问题，不影响功能", "部分功能受影响，但存在替代方案",
                                              "核心功能不可用，没有替代方案", "造成严重业务或安全影响"]},
                },
            )

            print(result.answers["department"])   # choice, confidence, probabilities
            print(result.answers["escalate"])     # noul P(yes)
            print(result.answers["severity"])     # score, legend, probabilities
components:
  securitySchemes:
    BearerAuth:
      type: http
      scheme: bearer
      description: 千问AI平台 API Key，格式：`Bearer $DASHSCOPE_API_KEY`。详见[获取 API Key](/api-reference/preparation/api-key)。
  schemas:
    DecisionModelRequest:
      type: object
      required:
        - model
        - state
        - questions
      properties:
        model:
          type: string
          description: 模型名，取值：`decision-model`（正式版）或 `decision-model-preview`（[2026 年 12 月 14 日下线](/changelog/model-deprecations/decision-model-preview#变更内容和影响)）。
          enum:
            - decision-model
            - decision-model-preview
        state:
          oneOf:
            - title: 文本
              type: string
              description: 直接传入业务文本，如工单内容、评论或一段对话。
            - title: 结构化对象
              type: object
              description: 传入结构化业务对象，对象会被序列化后送模型。
            - title: 数组
              type: array
              description: 传入数组（如多轮对话的消息列表），会被序列化后送模型。
          description: 待决策的业务状态：工单文本、对话或结构化对象（对象会被序列化后送模型）。
        image:
          type: object
          description: 单图输入，图片对全部问题可见，题目无需再引用；与 `images`、`assets` 互斥。
          properties:
            url:
              type: string
              description: 可公开访问的 HTTP/HTTPS 图像 URL，或 `data:image/png;base64,...` 格式的 Base64 Data URL（MIME 类型应与图像文件一致）。服务端会实际下载，跳转逐跳重新校验协议，禁止跳到 FTP 等非 HTTP(S) 协议。
            data_base64:
              type: string
              description: 图片字节的纯 Base64，不带 `data:image/...;base64,` 前缀；带前缀会返回 `IMAGE_BASE64_INVALID`，Data URL 请改用 `url`。
            type:
              type: string
              description: 固定 `image`。在 `image` / `images` 中可省略，在 `assets` 中必填。
              enum:
                - image
        images:
          type: array
          description: 多图输入，非空数组，元素格式与 `image` 相同。全部图片对全部问题可见，无法指定某题只看某张图；与 `image`、`assets` 互斥。
          items:
            type: object
            properties:
              url:
                type: string
                description: 可公开访问的 HTTP/HTTPS 图像 URL，或 Base64 Data URL。
              data_base64:
                type: string
                description: 图片字节的纯 Base64，不带 Data URL 前缀。
              type:
                type: string
                description: 固定 `image`，可省略。
                enum:
                  - image
        assets:
          type: object
          description: asset ID → 图片对象 的映射。key 为调用方自定义的非空字符串，即该图片的 asset ID。与 `image` / `images` 互斥（三者最多出现一个，显式 `null` 也算出现）。`assets` 中的图片不会自动对所有问题可见，而是按 ID 被引用的位置决定作用域：写在 `state` 里共享给全部题目，写在某题的 `instructions` / `criteria` 里则只属于该题。
          additionalProperties:
            type: object
            required:
              - type
            properties:
              type:
                type: string
                description: 固定 `image`。在 `assets` 中不可省略，缺失返回 `IMAGE_TYPE_INVALID`。
                enum:
                  - image
              url:
                type: string
                description: 可公开访问的 HTTP/HTTPS 图像 URL，或 Base64 Data URL。服务端会实际下载，跳转逐跳重新校验协议，禁止跳到 FTP 等非 HTTP(S) 协议。
              data_base64:
                type: string
                description: 图片字节的纯 Base64，不带 Data URL 前缀。`url` 与 `data_base64` 必须恰好一个非空，否则返回 `IMAGE_SOURCE_INVALID`。图片对象不接受未定义的字段，传入其他字段返回 `INVALID_FIELD`；历史字段 `format` 仍可携带，其值被忽略，实际格式按字节判定。
        questions:
          type: object
          description: 问题表。key 为调用方自定义的问题 id；value 为问题对象，字段如下。
          properties:
            type:
              type: string
              description: |-
                问题类型，取值：
                - `choice`：多选一
                - `noul`：是否判断
                - `score`：有序量表
              enum:
                - choice
                - noul
                - score
            instructions:
              description: 问题描述或评判标准，可为字符串、对象或数组。使用 `assets` 时，可在字符串值中引用 asset ID，把图片绑定到本题。
              oneOf:
                - type: string
                  title: 字符串
                - type: object
                  title: 对象
                - type: array
                  title: 数组
            criteria:
              description: |-
                - `choice`：选项名 → 选项描述 的映射（1–255 项，建议给全量选项并补 `other` 兜底）。
                - `noul`：可选 `{"true":…, "false":…}` 描述。
                - `score`：从低到高的等级描述数组（2–255 级，建议 3–7 级且每级可清晰区分）。
              oneOf:
                - type: object
                  title: choice 选项映射
                  description: "`choice` 类型：选项名 → 选项描述 的映射。"
                  additionalProperties:
                    type: string
                    description: 选项描述。
                - type: array
                  title: score 等级数组
                  description: "`score` 类型：从低到高的等级描述数组。"
                  items:
                    type: string
                    description: 等级描述，从低到高。
                - type: object
                  title: noul 描述
                  description: "`noul` 类型：可选的「是 / 否」描述。"
                  properties:
                    "true":
                      type: string
                      description: 「是」的描述。
                    "false":
                      type: string
                      description: 「否」的描述。
    DecisionModelResponse:
      type: object
      properties:
        model:
          type: string
          description: 模型名回显。
        request_id:
          type: string
          description: 请求 ID，用于问题排查。
        answers:
          type: object
          description: 答案表，key 与请求中的问题 id 一一对应，value 为答案对象，字段如下。
          properties:
            type:
              type: string
              description: 与问题类型一致（`choice` / `noul` / `score`）。
              enum:
                - choice
                - noul
                - score
            choice:
              type: string
              description: "`choice` 类型：选中的选项名。"
            noul:
              type: number
              description: "`noul` 类型：P(yes)，0=否 1=是。"
            score:
              type: number
              description: "`score` 类型：等级索引的概率加权期望，可落在两级之间（如 `1.43`）。"
            probabilities:
              type: object
              description: 每个选项 / 等级的概率（和为 1）。
              additionalProperties:
                type: number
                description: 概率值。
            confidence:
              type: number
              description: 该答案的置信度（`choice` / `score` 类型返回）。
            legend:
              type: object
              description: "`score` 类型：等级索引 → 等级描述。"
              additionalProperties:
                type: string
                description: 等级描述。
        usage:
          type: object
          description: 计量信息。
          properties:
            input_tokens:
              type: integer
              description: 输入 token 数。
        latency_ms:
          type: number
          description: 服务端耗时（毫秒）。
````
