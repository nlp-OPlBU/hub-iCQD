# 思考模式

DeepSeek 模型支持思考模式：在输出最终回答之前，模型会先输出一段思维链内容，以提升最终答案的准确性。

## 思考模式开关与思考强度控制

|           | 控制参数（OpenAI 格式）                              | 控制参数（Anthropic 格式）                              | 控制参数（Responses API 格式）                                             |
| --------- | -------------------------------------------- | ----------------------------------------------- | ------------------------------------------------------------------ |
| 思考模式开关(1) | `{"thinking": {"type": "enabled/disabled"}}` | `{"thinking": {"type": "enabled/disabled"}}`    | `{"reasoning": {"effort": "none/low/high/max"}}` / (none 表示关闭思考模式) |
| 思考强度控制(2) | `{"reasoning_effort": "low/high/max"}`       | `{"output_config": {"effort": "low/high/max"}}` | `{"reasoning": {"effort": "none/low/high/max"}}` / (none 表示关闭思考模式) |

(1) 思考模式默认打开，且 effort 默认为 `high` /&#x20;
(2) 用户设置的 effort 与模型推理 effort 映射表如下：

| 请求传入 effort | 实际映射 effort |
| ----------- | ----------- |
| minimal     | low         |
| low         | low         |
| medium      | high        |
| high        | high        |
| xhigh       | high        |
| max         | max         |
| ultra       | max         |

您在 OpenAI SDK 中使用 Chat Completion 设置 `thinking` 参数时，需要将 `thinking` 参数传入 `extra_body` 中：

```python
response = client.chat.completions.create(
  model="deepseek-flash",
  # ...
  reasoning_effort="high",
  extra_body={"thinking": {"type": "enabled"}},
)
```

## 输入输出参数

思考模式不支持 `temperature`、`presence_penalty`、`frequency_penalty` 参数。请注意，为了兼容已有软件，设置参数不会报错，但也不会生效。

`top_p` 的行为因模型而异：

- `deepseek-flash`：仅在思考模式下生效，有效取值范围为 `0.95`–`1.0`，低于 `0.95` 的取值会按 `0.95` 处理。在非思考模式下，该参数恒为 `1.0`，传入的值会被忽略。
- `deepseek-v4-pro`：思考模式下会忽略传入值（启用工具调用时固定为 `0.95`，否则为 `1.0`）；非思考模式下生效。即使提供了 `tools`，将 `tool_choice` 设为 `none` 也会关闭工具调用。

在思考模式下，思维链内容通过 `reasoning_content` 参数返回，与 `content` 同级。在后续轮次的请求中，`reasoning_content` 是否需要回传、是否会被拼接进上下文，取决于请求是否携带 `tools` 参数：

- 若请求**携带 `tools` 参数**：历史轮次的 `reasoning_content` 均应回传给 API，并会被拼接进上下文。详见[工具调用](#tool-calls)。
- 若请求**未携带 `tools` 参数**：`reasoning_content` 无需回传；即使传入 API，也会被忽略，不会拼接进上下文。详见[多轮对话拼接](#多轮对话拼接)。

## 多轮对话拼接

在每一轮对话过程中，模型会输出思维链内容（`reasoning_content`）和最终回答（`content`）。如果请求未携带 `tools` 参数，则在下一轮对话中，之前轮输出的思维链内容不会被拼接到上下文中，如下图所示：

![](https://api-docs.deepseek.com/zh-cn/img/deepseek_r1_multiround_example_cn.jpeg)

### 样例代码

下面的代码以 Python 语言为例，展示了如何访问思维链和最终回答，以及如何在多轮对话中进行上下文拼接。

**非流式**

```python
from openai import OpenAI
client = OpenAI(api_key="<DeepSeek API Key>", base_url="https://api.deepseek.com")

# Turn 1
messages = [{"role": "user", "content": "9.11 and 9.8, which is greater?"}]
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=messages,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}},
)

reasoning_content = response.choices[0].message.reasoning_content
content = response.choices[0].message.content

# Turn 2
# The reasoning_content will be ignored by the API
messages.append(response.choices[0].message)
messages.append({'role': 'user', 'content': "How many Rs are there in the word 'strawberry'?"})
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=messages,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}},
)
# ...
```

**流式**

```python
from openai import OpenAI
client = OpenAI(api_key="<DeepSeek API Key>", base_url="https://api.deepseek.com")

# Turn 1
messages = [{"role": "user", "content": "9.11 and 9.8, which is greater?"}]
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=messages,
    stream=True,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}},
)

reasoning_content = ""
content = ""

for chunk in response:
    if chunk.choices[0].delta.reasoning_content:
        reasoning_content += chunk.choices[0].delta.reasoning_content
    else:
        content += chunk.choices[0].delta.content

# Turn 2
# The reasoning_content will be ignored by the API
messages.append({"role": "assistant", "reasoning_content": reasoning_content, "content": content})
messages.append({'role': 'user', 'content': "How many Rs are there in the word 'strawberry'?"})
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=messages,
    stream=True,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}},
)
# ...
```

<a id="tool-calls"></a>

## 工具调用

DeepSeek 模型的思考模式支持工具调用功能。模型在输出最终答案之前，可以进行多轮的思考与工具调用，以提升答案的质量。其调用模式如下图所示：

![](https://api-docs.deepseek.com/zh-cn/img/thinking_with_tools.jpg)

请注意，携带了 `tools` 参数的请求，在后续所有请求中，必须完整回传 `reasoning_content` 给 API——即使该轮模型未实际进行工具调用。若您的代码中未正确回传 `reasoning_content`，API 会返回 400 报错。正确回传方法请您参考下面的样例代码。

### 样例代码

下面是一个简单的在思考模式下进行工具调用的样例代码：

```python
import os
import json
from openai import OpenAI
from datetime import datetime

# The definition of the tools
tools = [
    {
        "type": "function",
        "function": {
            "name": "get_date",
            "description": "Get the current date",
            "parameters": { "type": "object", "properties": {} },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get weather of a location, the user should supply the location and date.",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": { "type": "string", "description": "The city name" },
                    "date": { "type": "string", "description": "The date in format YYYY-mm-dd" },
                },
                "required": ["location", "date"],
            },
        },
    },
]

# The mocked version of the tool calls
def get_date_mock():
    return datetime.now().strftime("%Y-%m-%d")

def get_weather_mock(location, date):
    return "Cloudy 7~13°C"

TOOL_CALL_MAP = {
    "get_date": get_date_mock,
    "get_weather": get_weather_mock,
}

def run_turn(turn, messages):
    sub_turn = 1
    while True:
        response = client.chat.completions.create(
            model='deepseek-flash',
            messages=messages,
            tools=tools,
            reasoning_effort="high",
            extra_body={ "thinking": { "type": "enabled" } },
        )
        messages.append(response.choices[0].message)
        reasoning_content = response.choices[0].message.reasoning_content
        content = response.choices[0].message.content
        tool_calls = response.choices[0].message.tool_calls
        print(f"Turn {turn}.{sub_turn}\n{reasoning_content=}\n{content=}\n{tool_calls=}")
        # If there is no tool calls, then the model should get a final answer and we need to stop the loop
        if tool_calls is None:
            break
        for tool in tool_calls:
            tool_function = TOOL_CALL_MAP[tool.function.name]
            tool_result = tool_function(**json.loads(tool.function.arguments))
            print(f"tool result for {tool.function.name}: {tool_result}\n")
            messages.append({
                "role": "tool",
                "tool_call_id": tool.id,
                "content": tool_result,
            })
        sub_turn += 1
    print()

client = OpenAI(
    api_key=os.environ.get('DEEPSEEK_API_KEY'),
    base_url=os.environ.get('DEEPSEEK_BASE_URL'),
)

# The user starts a question
turn = 1
messages = [{
    "role": "user",
    "content": "How's the weather in Hangzhou Tomorrow",
}]
run_turn(turn, messages)

# The user starts a new question
turn = 2
messages.append({
    "role": "user",
    "content": "How's the weather in Guangzhou Tomorrow",
})
run_turn(turn, messages)
```

在 Turn 1 的每个子请求中，都携带了该 Turn 下产生的 `reasoning_content` 给 API，从而让模型继续之前的思考。`response.choices[0].message` 携带了 `assistant` 消息的所有必要字段，包括 `content`、`reasoning_content`、`tool_calls`。简单起见，可以直接用如下代码将消息 append 到 messages 结尾：

```
messages.append(response.choices[0].message)
```

这行代码等价于：

```
messages.append({
    'role': 'assistant',
    'content': response.choices[0].message.content,
    'reasoning_content': response.choices[0].message.reasoning_content,
    'tool_calls': response.choices[0].message.tool_calls,
})
```

且在 Turn 2 的请求中，我们仍然携带着 Turn1 所产生的 `reasoning_content` 给 API。

该代码的样例输出如下：

```text
Turn 1.1
reasoning_content="The user is asking about the weather in Hangzhou tomorrow. I need to get tomorrow's date first, then call the weather function."
content="Let me check tomorrow's weather in Hangzhou for you. First, let me get tomorrow's date."
tool_calls=[ChatCompletionMessageFunctionToolCall(id='call_00_kw66qNnNto11bSfJVIdlV5Oo', function=Function(arguments='{}', name='get_date'), type='function', index=0)]
tool result for get_date: 2026-04-19

Turn 1.2
reasoning_content="Today is 2026-04-19, so tomorrow is 2026-04-20. Now I'll call the weather function for Hangzhou."
content=''
tool_calls=[ChatCompletionMessageFunctionToolCall(id='call_00_H2SCW6136vWJGq9SQlBuhVt4', function=Function(arguments='{"location": "Hangzhou", "date": "2026-04-20"}', name='get_weather'), type='function', index=0)]
tool result for get_weather: Cloudy 7~13°C

Turn 1.3
reasoning_content='The weather result is in. Let me share this with the user.'
content="Here's the weather forecast for **Hangzhou tomorrow (April 20, 2026)**:\n\n- 🌤 **Condition:** Cloudy  \n- 🌡 **Temperature:** 7°C ~ 13°C (45°F ~ 55°F)\n\nIt'll be on the cooler side, so you might want to bring a light jacket if you're heading out! Let me know if you need anything else."
tool_calls=None

Turn 2.1
reasoning_content='The user is asking about the weather in Guangzhou tomorrow. Today is 2026-04-19, so tomorrow is 2026-04-20. I can directly call the weather function.'
content=''
tool_calls=[ChatCompletionMessageFunctionToolCall(id='call_00_8URkLt5NjmNkVKhDmMcNq9Mo', function=Function(arguments='{"location": "Guangzhou", "date": "2026-04-20"}', name='get_weather'), type='function', index=0)]
tool result for get_weather: Cloudy 7~13°C

Turn 2.2
reasoning_content='The weather result for Guangzhou is the same as Hangzhou. Let me share this with the user.'
content="Here's the weather forecast for **Guangzhou tomorrow (April 20, 2026)**:\n\n- 🌤 **Condition:** Cloudy  \n- 🌡 **Temperature:** 7°C ~ 13°C (45°F ~ 55°F)\n\nIt'll be cool and cloudy, so a light jacket would be a good idea if you're going out. Let me know if there's anything else you'd like to know!"
tool_calls=None
```

# 多轮对话

本指南将介绍如何使用 DeepSeek `/chat/completions` API 进行多轮对话。

DeepSeek `/chat/completions` API 是一个“无状态” API，即服务端不记录用户请求的上下文，用户在每次请求时，**需将之前所有对话历史拼接好后**，传递给对话 API。

使用 [联网工具](https://api-docs.deepseek.com/zh-cn/guides/web_tools.md) 或 [模型内容安全](https://api-docs.deepseek.com/zh-cn/guides/safety.md) 的请求，历史的回传方式不同，见 [联网工具 - 多轮对话](https://api-docs.deepseek.com/zh-cn/guides/web_tools.md#multi-turn)。

下面的代码以 Python 语言，展示了如何进行上下文拼接，以实现多轮对话。

```python
from openai import OpenAI
client = OpenAI(api_key="<DeepSeek API Key>", base_url="https://api.deepseek.com")

# Round 1
messages = [{"role": "user", "content": "What's the highest mountain in the world?"}]
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=messages,
)

messages.append(response.choices[0].message)
print(f"Messages Round 1: {messages}")

# Round 2
messages.append({"role": "user", "content": "What is the second?"})
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=messages,
)

messages.append(response.choices[0].message)
print(f"Messages Round 2: {messages}")
```

***

在**第一轮**请求时，传递给 API 的 `messages` 为：

```json
[
    {"role": "user", "content": "What's the highest mountain in the world?"}
]
```

在**第二轮**请求时：

1. 要将第一轮中模型的输出添加到 `messages` 末尾
2. 将新的提问添加到 `messages` 末尾

最终传递给 API 的 `messages` 为：

```json
[
    {"role": "user", "content": "What's the highest mountain in the world?"},
    {"role": "assistant", "content": "The highest mountain in the world is Mount Everest."},
    {"role": "user", "content": "What is the second?"}
]
```


# 图像理解

`deepseek-flash` 模型支持在文本之外输入图片，你可以让模型描述图片、识别截图中的文字、分析图表等。旧模型名 `deepseek-v4-flash-vision-exp` 仍可调用，但该模型已下线，其请求同样由最新的 Flash 模型承接。

支持的图片格式：**JPEG、PNG、GIF、WebP**。格式由文件实际内容判断，而非文件名或声明的 MIME 类型。

***

## 传入图片

共有三种方式向模型提供图片，均使用标准的 OpenAI 兼容对话补全格式，即 `content` 为一个块（block）数组，而非纯字符串。同样的三种方式也适用于 [Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api.md#image-input)，图片以 `input_image` 内容块承载。

### 1. Base64 编码图片（内联）

将图片编码后以 `data:` URL 的形式直接嵌入请求。这是本地文件最简单的方式。编码后的数据会计入 **48 MiB** 请求体大小限制（见 [限制](#limits)）。

```python
import base64
from openai import OpenAI

client = OpenAI(api_key="<DeepSeek API Key>", base_url="https://api.deepseek.com")

with open("image.jpg", "rb") as f:
    b64 = base64.b64encode(f.read()).decode("utf-8")

response = client.chat.completions.create(
    model="deepseek-flash",
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "这张图片里有什么？"},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                },
            ],
        },
    ],
)
print(response.choices[0].message.content)
```

```bash
curl https://api.deepseek.com/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <DeepSeek API Key>" \
  -d '{
    "model": "deepseek-flash",
    "messages": [
      {
        "role": "user",
        "content": [
          {"type": "text", "text": "这张图片里有什么？"},
          {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,<BASE64_DATA>"}}
        ]
      }
    ]
  }'
```

### 2. 外部图片 URL

传入一个可公开访问的 `http(s)` 链接，模型会自动下载图片。URL 长度最多 **8192 个字符**，图片文件最大 **32 MiB**，且需在 **60 秒**内完成下载。如果链接超长，请改用 base64 data URL 或 Files API。

```python
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "描述一下这张图片。"},
                {
                    "type": "image_url",
                    "image_url": {"url": "https://example.com/image.jpg"},
                },
            ],
        },
    ],
)
print(response.choices[0].message.content)
```

### 3. 引用通过 Files API 上传的文件

通过 [Files API](https://api-docs.deepseek.com/zh-cn/guides/files_api.md) 上传一次图片，之后在请求中用其 `file_id` 引用。当你需要在多个请求中复用同一张图片，或图片会让请求体超过 48 MiB 内联限制时，这是最佳选择。与内联图片不同，通过 Files API `file_id` 引用的图片最大可达 64 MiB，且不受 32 MiB 单图检查限制。

使用 `file` 内容块，填入返回的 `file_id`（形如 `file-api-...`）：

```python
response = client.chat.completions.create(
    model="deepseek-flash",
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "这张图片里有什么？"},
                {"type": "file", "file_id": "file-api-xxxxxxxxxxxxxxxx"},
            ],
        },
    ],
)
print(response.choices[0].message.content)
```

此外，`file` 块也可以通过 `file_data` 以 base64 形式内联携带图片（`file_data` 与 `file_id` 二者互斥）：

```json
{
  "type": "file",
  "file_data": "data:image/jpeg;base64,<BASE64_DATA>",
  "filename": "image.jpg"
}
```

***

## 细节级别（Detail Level）

对于 `image_url` 输入，你可以选填 `detail` 字段来控制图片的处理方式：

| 取值         | 行为                                        |
| ---------- | ----------------------------------------- |
| `low`      | 推理前将图片缩放到 512×512。当不需要精细视觉细节时更快、更省 token。 |
| `high`     | 保留原图。（为兼容性提供，等价于 `original`。）             |
| `original` | 保留原图。                                     |
| `auto`     | 自动选择。当前等价于 `original`。                    |

```json
{
  "type": "image_url",
  "image_url": {"url": "https://example.com/image.jpg", "detail": "low"}
}
```

***

## 何时使用 Files API

内联图片（base64 或 `file_data`）会计入 **48 MiB** 的请求体大小限制。以下情况建议使用 [Files API](https://api-docs.deepseek.com/zh-cn/guides/files_api.md)：

- 单个请求会超过请求体大小限制。
- 图片超过 32 MiB（只有通过 Files API 才能使用）。
- 你在多个请求中引用同一张图片，希望避免每次重复上传。

***

<a id="token-usage"></a>

## Token 用量

图片会根据其尺寸换算成 token，并与文本 token 一起计费。

在进入模型前，每张图片都会被自动缩放：

- 总像素小于约 544×544 的图片会被保持长宽比放大；
- 更大的图片会被保持长宽比缩小，缩小后的总像素约相当于 **1300×1300** 的图片。

因此，每张图片消耗的 token 数存在上限（**1024** 个）：例如 2000×2000 和 5000×5000 的图片，经缩放后消耗的 token 数是相同的。单个请求包含多张图片时，每张图片独立按同一规则计算，不存在额外的计算方式。

如需估算具体尺寸图片的 token 消耗，请使用 [Token 与用量计算](https://api-docs.deepseek.com/zh-cn/quick_start/token_usage.md) 页面的图片 Token 计算器。

***

<a id="limits"></a>

## 限制

| 限制项                             | 数值                                                 |
| ------------------------------- | -------------------------------------------------- |
| 支持的格式                           | JPEG、PNG、GIF、WebP                                  |
| 外部 URL 长度                       | 8192 个字符                                           |
| 请求体大小                           | 48 MiB                                             |
| 单张图片文件大小上限（base64 / 外部 URL）     | 32 MiB                                             |
| 单张图片文件大小上限（Files API `file_id`） | 64 MiB                                             |
| 单个请求最大图片数                       | 600                                                |
| 单个请求图片总大小                       | 不含 `file_id` 图片最多 64 MiB；包含 `file_id` 图片最高 200 MiB |
| 图片最大尺寸                          | 单边最长 8192 像素；单个请求包含 15 张及以上图片时，降为单边最长 4096 像素      |

Files API 上传文件的存储与上传配额见 [Files API：限制](https://api-docs.deepseek.com/zh-cn/guides/files_api.md#limits)。

***

## 使用限制

- 图片可以出现在 `user`、`system` 和 `tool` 消息中。`assistant` 消息携带图片会返回 `400` 错误。

开启 [模型内容安全](https://api-docs.deepseek.com/zh-cn/guides/safety.md) 后，送入模型的图片会经过审核。图片未通过审核时，响应以拒答结束，并指出是哪些图片，见 [处理拒答](https://api-docs.deepseek.com/zh-cn/guides/safety.md#handling-refusals)。

***

## 在 Anthropic API 中使用图片

除了上面的 OpenAI 兼容端点，你也可以通过 Anthropic 兼容的 `/messages` 端点发送图片（`base_url` 为 `https://api.deepseek.com/anthropic`）。基础配置请参考 [Anthropic API](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api.md)。

区别在于图片内容块的结构。Anthropic 不使用 `image_url`，而是使用 `image` 块，其 `source` 对象的 `type` 为 `base64`、`url` 或 `file` 之一：

```python
import anthropic

client = anthropic.Anthropic()  # ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic

message = client.messages.create(
    model="deepseek-flash",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "这张图片里有什么？"},
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": "<BASE64_DATA>",
                    },
                },
            ],
        },
    ],
)
print(message.content)
```

三种 `source` 变体与上面的 OpenAI 方式一一对应：

| `source.type` | 对应的 OpenAI 方式       | 说明                                                                       |
| ------------- | ------------------- | ------------------------------------------------------------------------ |
| `base64`      | Base64 编码图片         | 需要 `media_type` 字段（`image/jpeg`、`image/png`、`image/gif` 或 `image/webp`）。 |
| `url`         | 外部图片 URL            | 最多 8192 个字符。                                                             |
| `file`        | Files API `file_id` | 需要请求头 `anthropic-beta: files-api-2025-04-14`。                            |

***

<a id="responses-api"></a>

## 在 Responses API 中使用图片

`deepseek-flash` 模型同样支持通过 OpenAI 兼容的 [Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api.md#image-input) 传入图片。三种传入方式（base64 data URL、外部 `http(s)` URL、Files API `file_id`）与[限制](#limits)均与上文一致，只有内容块的结构不同——图片以 `input_image` 内容块承载，可出现在 `user` / `developer` 消息或 `function_call_output` / `custom_tool_call_output` item 的 `output` 中：

```python
response = client.responses.create(
    model="deepseek-flash",
    input=[
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": "这张图片里有什么？"},
                {"type": "input_image", "image_url": "https://example.com/image.jpg", "detail": "low"},
            ],
        },
    ],
)
print(response.output_text)
```

`input_image` 内容块支持 `detail` 字段，语义与上文一致（`low` / `high` / `original` / `auto`）。通过 `file_id` 传图时 `detail` 被忽略；`image_url` 与 `file_id` 互斥。

字段语义、使用限制（`assistant` 消息中的图片会返回 `400` 错误）以及工具输出中的图片，请参阅 [Responses API 指南](https://api-docs.deepseek.com/zh-cn/guides/responses_api.md#image-input)。
