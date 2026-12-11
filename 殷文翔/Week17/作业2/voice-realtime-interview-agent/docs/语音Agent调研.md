从你提供的材料来看，主要涉及两种 Agent 产品：**容联云 Voice Agent（企业语音业务智能体）和 Aquria AI Interview（AI 研究访谈智能体）**。

两者虽然面向不同业务，但底层产品理念高度相似：将传统的固定流程自动化，升级为基于业务目标、专业角色、行为约束、上下文理解和工具调用的自主任务执行系统。

其中，容联云更强调**业务执行闭环**，Aquria 更强调**专业研究方法与动态探索**。

# **一、产品模式：从流程驱动到 Agent 驱动**

容联云提出的核心理念是：

**给 Agent 一个岗位，而不是画一套流程。**

传统机器人需要预先穷举用户可能的回答，并设计相应的流程分支；Agent 模式则通过定义岗位职责、工作目标、行为规则与业务能力，让模型根据实际对话自主判断下一步行动。

| 维度   | 传统流程机器人   | Agent 模式          |
| ---- | --------- | ----------------- |
| 驱动方式 | 固定流程      | 业务目标              |
| 配置方式 | 流程图、判断节点  | Role、Prompt、Skill |
| 对话逻辑 | 预设分支      | 动态判断              |
| 上下文  | 预设变量、节点状态 | 连续对话上下文           |
| 业务执行 | 固定接口节点    | 按需调用工具            |
| 异常处理 | 预设异常分支    | 自主判断、规则约束、转接      |
| 扩展方式 | 修改业务流程    | 增加 Skill 或 Agent  |
| 最终产出 | 完成预设流程    | 达成业务或研究目标         |

这并不意味着完全取消流程，而是将流程从全局对话控制层，下沉到具体的业务技能、专业方法和必要的行为约束中。

# **二、产品整体流程**

这类产品可以拆分成三个阶段：**Agent 配置阶段、实时任务执行阶段、任务结束后的分析运营阶段。**

根据两款产品材料抽象出的通用 Agent 产品架构，非官方内部架构图。

## **1. 配置阶段（Build）**

企业业务人员不需要编写完整的对话程序，而是通过配置平台创建一个数字员工。

| 配置模块          | 配置内容                |
| ------------- | ------------------- |
| Agent 管理      | 名称、身份、岗位、职责         |
| Prompt 管理     | 任务目标、工作说明书、沟通规则     |
| Skill 管理      | 业务技能、触发条件、处理步骤      |
| Function 管理   | 外部 API、工具、业务系统接口    |
| 知识库           | 企业资料、产品知识、行业术语      |
| Customer Data | 姓名、订单、账单、服务记录等变量    |
| 语音配置          | 模型、音色、VAD、静默等待      |
| 转接配置          | 人工转接、其他 Agent 协作    |
| 话后分析          | 摘要、标签、结果提取规则        |
| 测试与发布         | Web 测试、真实电话测试、上线与下线 |

容联云已经将上述多项能力封装成可配置、可测试、可运营的平台功能。

粘贴的文本 (1)(20261202-032717).txt



## **2. 实时执行阶段（Runtime）**

Agent 接通电话后，持续运行一个理解、判断、执行、反馈的循环。

例如，一个餐饮预约 Agent：

| 对话                     | Agent 内部行为      |
| ---------------------- | --------------- |
| 用户：周五晚上还有四人桌吗？         | 识别预约意图，提取时间、人数  |
| Agent：19:30 有位置，需要预留吗？ | 调用预约查询工具，等待用户确认 |
| 用户：可以                  | 确认执行意愿          |
| Agent：已经为您预约成功         | 调用预约接口，读取执行结果   |
| Agent：稍后发送确认短信         | 触发短信通知          |

这里的核心不是生成一段合适的回复，而是**根据对话决定是否执行真实业务操作**。

## **3. 任务结束阶段（Post-processing）**

通话结束之后，将非结构化的对话转换成结构化的业务数据，包括完整录音、对话转写、话后摘要、用户意图、任务完成情况、关键字段、后续待办事项，以及业务系统回写。

需要注意，提取信息与实际执行是两件事。例如识别出客户希望明天下午三点回访，不代表系统已经完成回访排期，仍需要调用相应业务接口。

粘贴的文本 (1)(20261202-032717).txt



# **三、用到的核心技术**

从技术架构上，可以将其拆分为六层。

L6

**产品与运营层**

Agent Studio

测试发布

话后分析

L5

**业务能力层**

Skill

Function

CRM / API

L4

**Agent 编排层**

角色与规则

决策与状态

多 Agent 协作

L3

**知识与数据层**

知识检索

客户数据

上下文

L2

**AI 模型层**

音频大模型

语义推理

语音生成

L1

**实时通信层**

电话通道

全双工

VAD / 降噪

根据已披露功能整理的逻辑技术分层。

| 核心技术                      | 技术作用                     |
| ------------------------- | ------------------------ |
| 端到端原生音频模型                 | 直接理解音频中的语义、语气和上下文，生成语音响应 |
| LLM 大语言模型                 | 意图理解、推理、追问、任务判断          |
| Full Duplex 全双工           | 支持边听边说、用户打断、实时应变         |
| VAD 语音活动检测                | 判断用户何时开始说话、停止说话          |
| 音频降噪                      | 处理环境杂音、复杂通话环境            |
| Voice Cloning 音色克隆        | 定制数字员工的声音和表达特点           |
| Prompt Engineering        | 定义岗位、目标、行为准则和沟通边界        |
| Knowledge Retrieval 知识检索  | 结合企业知识回答专业问题             |
| Function Calling          | 调用外部工具和企业系统              |
| Context Management        | 管理多轮对话、客户信息和任务状态         |
| Multi-Agent Collaboration | 不同岗位、权限、专业能力之间的协作        |
| Guardrails 语义护栏           | 约束模型输出和业务行为，降低幻觉         |
| Information Extraction    | 从对话中提取结构化字段、标签和摘要        |
| Data Security             | 数据隔离、隐私加密与合规审计           |

容联云材料明确提出原生音频架构、全双工交互、知识库、语义护栏、业务系统直连、多 Agent 协作等能力，并宣称首字响应小于 500ms。该延迟是产品宣传指标，材料没有提供独立测试条件。

粘贴的文本 (1)(20261202-032717).txt



## **传统语音架构与原生音频架构**

**传统级联语音架构**

**端到端原生音频架构**

原生音频架构的主要价值在于降低中间转换带来的延迟与信息损失，更好地保留用户的情绪、语气、停顿等信息。但实际产品仍可能使用独立的转写、审核和工具调用模块，并非所有业务能力都必须在一个模型中完成。

# **四、Agent 的核心设计**

## **1. Role + Prompt + Skill + Function**

容联云明确提出的公式是：

**Voice Agent = Agent 角色 + Prompt 规则 + Skill 能力**

进一步拆解其业务能力，可以得到以下四级设计。

**Role — 岗位身份**

我是谁、负责什么业务、拥有什么职责。

类似员工的岗位说明。

**Prompt — 行为规则**

应该如何沟通、如何判断、遵守哪些约束。

类似员工的工作手册。

**Skill — 业务技能**

在什么情况下，用什么方法完成一类任务。

类似员工的专业能力与 SOP。

**Function — 原子工具**

具体如何查询数据、修改记录、调用系统。

类似员工可以操作的业务软件。

其中，**Skill 和 Function 的区别非常重要**。

Skill 是一个完整的业务处理能力，可以包含判断条件、业务步骤、多个工具和完成标准；Function 是具体的、可被调用的原子操作。材料也明确提到 Skill 通过关联 Function 和业务接口执行系统操作。

粘贴的文本 (1)(20261202-032717).txt



例如：

**Agent：售后客服专员**

- **Skill：订单查询**

  Function：查询订单、查询物流
- **Skill：退款处理**

  Function：查询退款资格、创建退款申请、查询退款结果
- **Skill：售后回访**

  Function：查询历史工单、创建回访记录、预约回访
- **Skill：异常处理**

  Function：创建升级工单、转接人工

这种设计可以让不同 Agent 复用同一个 Skill，也可以让不同 Skill 复用同一个 Function，避免每新增一个业务场景就重新开发整套系统。

## **2. Agent 内部决策机制**

如果将产品理念落实为工程设计，一个 Agent 在运行时需要维护以下状态：

| 状态模块             | 作用           |
| ---------------- | ------------ |
| Goal             | 当前需要达成的目标    |
| Context          | 当前会话完整上下文    |
| Customer Profile | 当前客户的业务数据    |
| Task State       | 任务进度、已完成事项   |
| Available Skills | 当前允许使用的技能    |
| Constraints      | 业务规则、权限和合规限制 |
| Tool Results     | 外部工具执行结果     |
| Next Action      | 下一步行动        |

Agent 根据这些信息不断选择下一步行动：回答、追问、确认、检索知识、调用 Skill、调用 Function、等待、转接或结束任务。

这可以抽象为一种 **Observe → Decide → Act → Update** 的运行循环。

## **3. Agent 的自主性与可控性**

企业级 Agent 不能无限制地自主决策。需要同时具备灵活性和确定性。

| 适合交给 LLM 判断 | 适合使用确定性规则 |
| ----------- | --------- |
| 用户意图识别      | 身份核验是否通过  |
| 自然语言表达      | 业务操作权限    |
| 动态追问        | 金额及数值计算   |
| 信息理解与归纳     | API 参数校验  |
| 选择适合的 Skill | 敏感操作二次确认  |
| 判断对话是否需要继续  | 任务执行成功与否  |

推荐的设计方式是：**LLM 负责理解与决策，Skill 负责业务处理规范，Function 负责确定性的系统执行。**

这样既能发挥大模型的灵活性，又能避免模型直接决定不可控的业务结果。

# **五、Aquria 的两种 Agent 设计模式**

Aquria 的价值在于，它进一步将 Agent 的自主性按照不同研究目标进行分级，而不是所有场景都采用同一套对话逻辑。

其核心是两种访谈模式：

**Flow Interview**

流式访谈 · 定量主导

主流程固定，允许题内动态追问，确保研究结果可比较。

**Emergent Interview**

衍式访谈 · 定性主导

研究目标固定，问题和访谈路径根据新线索动态生成。

## **两种模式的区别**

| 设计维度      | Flow 流式       | Emergent 衍式    |
| --------- | ------------- | -------------- |
| 核心目标      | 标准化测量         | 深度探索           |
| 研究方法      | 定量主导、定性深化     | 定性主导、定量辅助      |
| 问题来源      | 预设访谈提纲        | 提纲与动态生成        |
| 执行路径      | 条件逻辑控制        | 上下文驱动          |
| Agent 自主性 | 相对受限          | 相对开放           |
| 追问方式      | 围绕当前问题深入      | 根据新线索衍生问题      |
| 结果一致性     | 高             | 相对较低           |
| 信息探索能力    | 预设范围内深入       | 发掘未知需求         |
| 典型场景      | 概念测试、价格测试、满意度 | 消费动机、行为路径、创新探索 |
| 输出结果      | 可比较的数据及原因     | 深度洞察、主题、行为模式   |

两者都融合定量与定性能力，区别在于哪一种研究方法主导 Agent 的执行逻辑。

粘贴的文本 (1)(20261202-032717).txt



## **Flow Agent 的实现设计**

如果按照材料中的产品逻辑进行技术实现，可以采用 **状态机 + LLM** 的混合架构。

\#chatgpt-mermaid-\_r_qp\_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(13, 13, 13);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_qp\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_qp\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_qp\_ .error-icon{fill:rgb(243, 243, 243);}#chatgpt-mermaid-\_r_qp\_ .error-text{fill:rgb(13, 13, 13);stroke:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_qp\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_qp\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_qp\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_qp\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_qp\_ .marker{fill:rgb(143, 143, 143);stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qp\_ .marker.cross{stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qp\_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-\_r_qp\_ p{margin:0;}#chatgpt-mermaid-\_r_qp\_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ .cluster-label text{fill:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ .cluster-label span{color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-\_r_qp\_ .label text,#chatgpt-mermaid-\_r_qp\_ span{fill:rgb(13, 13, 13);color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ .node rect,#chatgpt-mermaid-\_r_qp\_ .node circle,#chatgpt-mermaid-\_r_qp\_ .node ellipse,#chatgpt-mermaid-\_r_qp\_ .node polygon,#chatgpt-mermaid-\_r_qp\_ .node path{fill:rgb(226, 242, 230);stroke:rgb(107, 198, 127);stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .rough-node .label text,#chatgpt-mermaid-\_r_qp\_ .node .label text,#chatgpt-mermaid-\_r_qp\_ .image-shape .label,#chatgpt-mermaid-\_r_qp\_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-\_r_qp\_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .rough-node .label,#chatgpt-mermaid-\_r_qp\_ .node .label,#chatgpt-mermaid-\_r_qp\_ .image-shape .label,#chatgpt-mermaid-\_r_qp\_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-\_r_qp\_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-\_r_qp\_ .root .anchor path{fill:rgb(143, 143, 143)!important;stroke-width:0;stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qp\_ .arrowheadPath{fill:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qp\_ .edgePath .path{stroke:rgb(143, 143, 143);stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .flowchart-link{stroke:rgb(143, 143, 143);fill:none;}#chatgpt-mermaid-\_r_qp\_ .edgeLabel{background-color:rgb(252, 252, 252);text-align:center;}#chatgpt-mermaid-\_r_qp\_ .edgeLabel p{background-color:rgb(252, 252, 252);}#chatgpt-mermaid-\_r_qp\_ .edgeLabel rect{opacity:0.5;background-color:rgb(252, 252, 252);fill:rgb(252, 252, 252);}#chatgpt-mermaid-\_r_qp\_ .labelBkg{background-color:rgba(252, 252, 252, 0.5);}#chatgpt-mermaid-\_r_qp\_ .cluster rect{fill:rgb(243, 243, 243);stroke:rgba(0, 0, 0, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .cluster text{fill:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ .cluster span{color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:12px;background:rgb(243, 243, 243);border:1px solid rgba(0, 0, 0, 0.1);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-\_r_qp\_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qp\_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-\_r_qp\_ .icon-shape,#chatgpt-mermaid-\_r_qp\_ .image-shape{background-color:rgb(252, 252, 252);text-align:center;}#chatgpt-mermaid-\_r_qp\_ .icon-shape p,#chatgpt-mermaid-\_r_qp\_ .image-shape p{background-color:rgb(252, 252, 252);padding:2px;}#chatgpt-mermaid-\_r_qp\_ .icon-shape .label rect,#chatgpt-mermaid-\_r_qp\_ .image-shape .label rect{opacity:0.5;background-color:rgb(252, 252, 252);fill:rgb(252, 252, 252);}#chatgpt-mermaid-\_r_qp\_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-\_r_qp\_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-\_r_qp\_ .node .neo-node{stroke:rgb(107, 198, 127);}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_qp\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_qp\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node .neo-line path{stroke:rgb(107, 198, 127);filter:none;}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_qp\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_qp\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qp\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_qp\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qp\_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(0, 105, 42);}#chatgpt-mermaid-\_r_qp\_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(0, 105, 42);}#chatgpt-mermaid-\_r_qp\_ .node tspan[font-weight="normal"],#chatgpt-mermaid-\_r_qp\_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-\_r_qp\_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(237, 250, 242);stroke:rgb(166, 211, 184);stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .node rect,#chatgpt-mermaid-\_r_qp\_ .node circle,#chatgpt-mermaid-\_r_qp\_ .node ellipse,#chatgpt-mermaid-\_r_qp\_ .node polygon,#chatgpt-mermaid-\_r_qp\_ .node path{fill:rgb(217, 244, 228);stroke:rgba(0, 0, 0, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_qp\_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-\_r_qp\_ .mermaid-decision .label-container{fill:rgb(237, 250, 242);stroke:rgb(195, 220, 205);stroke-dasharray:2,2;}#chatgpt-mermaid-\_r_qp\_ .edgePaths .flowchart-link{stroke:rgb(143, 143, 143);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-\_r_qp\_ .marker{fill:rgb(143, 143, 143);stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qp\_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}预设研究提纲执行当前问题理解用户回答信息是否充分LLM 动态追问结构化记录是否完成提纲条件逻辑选择下一题结束并生成结果否是否是

状态机负责题目顺序、跳题逻辑、必答题覆盖率；LLM 负责理解回答、自然表达和深度追问。

适合强调标准化、准确性、业务合规性的场景。

## **Emergent Agent 的实现设计**

衍式访谈则更适合 **Goal-driven Agent + 动态任务规划**。

\#chatgpt-mermaid-\_r_qq\_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(13, 13, 13);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_qq\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_qq\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_qq\_ .error-icon{fill:rgb(243, 243, 243);}#chatgpt-mermaid-\_r_qq\_ .error-text{fill:rgb(13, 13, 13);stroke:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_qq\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_qq\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_qq\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_qq\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_qq\_ .marker{fill:rgb(143, 143, 143);stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qq\_ .marker.cross{stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qq\_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-\_r_qq\_ p{margin:0;}#chatgpt-mermaid-\_r_qq\_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ .cluster-label text{fill:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ .cluster-label span{color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-\_r_qq\_ .label text,#chatgpt-mermaid-\_r_qq\_ span{fill:rgb(13, 13, 13);color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ .node rect,#chatgpt-mermaid-\_r_qq\_ .node circle,#chatgpt-mermaid-\_r_qq\_ .node ellipse,#chatgpt-mermaid-\_r_qq\_ .node polygon,#chatgpt-mermaid-\_r_qq\_ .node path{fill:rgb(226, 242, 230);stroke:rgb(107, 198, 127);stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .rough-node .label text,#chatgpt-mermaid-\_r_qq\_ .node .label text,#chatgpt-mermaid-\_r_qq\_ .image-shape .label,#chatgpt-mermaid-\_r_qq\_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-\_r_qq\_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .rough-node .label,#chatgpt-mermaid-\_r_qq\_ .node .label,#chatgpt-mermaid-\_r_qq\_ .image-shape .label,#chatgpt-mermaid-\_r_qq\_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-\_r_qq\_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-\_r_qq\_ .root .anchor path{fill:rgb(143, 143, 143)!important;stroke-width:0;stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qq\_ .arrowheadPath{fill:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qq\_ .edgePath .path{stroke:rgb(143, 143, 143);stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .flowchart-link{stroke:rgb(143, 143, 143);fill:none;}#chatgpt-mermaid-\_r_qq\_ .edgeLabel{background-color:rgb(252, 252, 252);text-align:center;}#chatgpt-mermaid-\_r_qq\_ .edgeLabel p{background-color:rgb(252, 252, 252);}#chatgpt-mermaid-\_r_qq\_ .edgeLabel rect{opacity:0.5;background-color:rgb(252, 252, 252);fill:rgb(252, 252, 252);}#chatgpt-mermaid-\_r_qq\_ .labelBkg{background-color:rgba(252, 252, 252, 0.5);}#chatgpt-mermaid-\_r_qq\_ .cluster rect{fill:rgb(243, 243, 243);stroke:rgba(0, 0, 0, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .cluster text{fill:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ .cluster span{color:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:12px;background:rgb(243, 243, 243);border:1px solid rgba(0, 0, 0, 0.1);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-\_r_qq\_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(13, 13, 13);}#chatgpt-mermaid-\_r_qq\_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-\_r_qq\_ .icon-shape,#chatgpt-mermaid-\_r_qq\_ .image-shape{background-color:rgb(252, 252, 252);text-align:center;}#chatgpt-mermaid-\_r_qq\_ .icon-shape p,#chatgpt-mermaid-\_r_qq\_ .image-shape p{background-color:rgb(252, 252, 252);padding:2px;}#chatgpt-mermaid-\_r_qq\_ .icon-shape .label rect,#chatgpt-mermaid-\_r_qq\_ .image-shape .label rect{opacity:0.5;background-color:rgb(252, 252, 252);fill:rgb(252, 252, 252);}#chatgpt-mermaid-\_r_qq\_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-\_r_qq\_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-\_r_qq\_ .node .neo-node{stroke:rgb(107, 198, 127);}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_qq\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_qq\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node .neo-line path{stroke:rgb(107, 198, 127);filter:none;}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_qq\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_qq\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qq\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_qq\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_qq\_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(0, 105, 42);}#chatgpt-mermaid-\_r_qq\_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(0, 105, 42);}#chatgpt-mermaid-\_r_qq\_ .node tspan[font-weight="normal"],#chatgpt-mermaid-\_r_qq\_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-\_r_qq\_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(237, 250, 242);stroke:rgb(166, 211, 184);stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .node rect,#chatgpt-mermaid-\_r_qq\_ .node circle,#chatgpt-mermaid-\_r_qq\_ .node ellipse,#chatgpt-mermaid-\_r_qq\_ .node polygon,#chatgpt-mermaid-\_r_qq\_ .node path{fill:rgb(217, 244, 228);stroke:rgba(0, 0, 0, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_qq\_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-\_r_qq\_ .mermaid-decision .label-container{fill:rgb(237, 250, 242);stroke:rgb(195, 220, 205);stroke-dasharray:2,2;}#chatgpt-mermaid-\_r_qq\_ .edgePaths .flowchart-link{stroke:rgb(143, 143, 143);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-\_r_qq\_ .marker{fill:rgb(143, 143, 143);stroke:rgb(143, 143, 143);}#chatgpt-mermaid-\_r_qq\_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}研究目标与主题开放式提问理解用户回答识别新线索与信息缺口评估线索研究价值是否值得深入动态生成追问切换其他研究主题更新研究上下文是否满足研究目标结构化分析与洞察是否否是

这类 Agent 需要额外维护研究主题、已覆盖问题、潜在线索、信息缺口、追问深度、对话时间预算和结束条件，防止访谈无限延伸或者偏离研究目标。

注意，Aquria 材料描述的是产品行为与研究方法，并未披露其具体内部算法。以上两张流程图属于基于产品特点推导的可行实现方案。

# **六、多 Agent 的设计**

容联云还提出了多 Agent 协作模式，将复杂业务分配给具有不同职责和权限的 Agent，并继承已有对话上下文。

一种可行的中心路由式多 Agent 架构，并非容联云已披露的具体实现。

多 Agent 并不是简单地部署多个大模型，而是将业务职责、专业知识、可用工具和操作权限进行隔离。

例如销售 Agent 可以介绍产品，但没有退款权限；售后 Agent 可以创建售后工单，但不能超权限提供赔偿；超出权限的任务可以转给具备相应权限的 Agent 或人工坐席。

转接时应当传递已有对话、用户信息、任务进度、已执行操作、工具返回结果以及转接原因，避免用户重复描述问题。

# **七、如果要复刻这种产品，推荐的技术栈**

以下是可供研发参考的技术选型，并非材料中披露的实际技术栈。

| 模块       | 推荐技术方案                              |
| -------- | ----------------------------------- |
| 前端配置平台   | React / Next.js                     |
| 后端服务     | Python FastAPI / Node.js            |
| 实时音频通信   | WebRTC、WebSocket、SIP                |
| 实时语音模型   | GPT Realtime、Qwen Omni 等同类模型        |
| Agent 引擎 | 自研 Agent Runtime / LangGraph        |
| 流程及状态控制  | FSM 状态机、Graph 编排                    |
| 动态决策     | LLM Tool Calling                    |
| 知识库      | RAG、Embedding、向量检索                  |
| 向量数据库    | pgvector / Milvus / Qdrant          |
| 业务数据库    | PostgreSQL                          |
| 会话状态     | Redis                               |
| 工具接入     | REST API、Function Calling、MCP       |
| 多 Agent  | Router + Specialist Agent + Handoff |
| 结构化输出    | JSON Schema / Pydantic              |
| 异步任务     | Celery / 消息队列                       |
| 录音存储     | S3 兼容对象存储                           |
| 可观测性     | Langfuse / OpenTelemetry            |
| 安全控制     | RBAC、数据脱敏、审计日志                      |

其中最值得投入自研的部分并不一定是语音模型，而是 Agent Runtime、Skill 管理、业务状态管理、动态任务规划和评估体系，因为这些模块决定了产品的业务差异化能力。

# **八、产品的核心壁垒**

| 层级       | 能力             | 产品差异化潜力 |
| -------- | -------------- | ------- |
| 基础模型     | 通用语音、语言理解      | 相对较低    |
| 实时交互     | 低延迟、打断、自然对话    | 中等      |
| Agent 编排 | 动态决策、状态控制      | 较高      |
| 专业 Skill | 行业知识与业务处理方法    | 高       |
| 企业系统集成   | 真实业务执行与闭环      | 高       |
| 专业方法论    | 研究方法、行业经验、判断标准 | 高       |
| 运营与评估    | 持续测试、质量评估、策略优化 | 高       |

容联云的产品价值是将企业优秀员工的业务处理能力进行数字化；Aquria 的产品价值是将专业研究人员的研究方法与判断能力进行数字化。

两者的共同点都是把原本依赖人的专业经验，沉淀成可以规模化执行的 Agent 能力。

# **九、最终总结**

如果将两种产品融合成一套通用的 Agent 平台，我会采用以下设计：

## **Agent Studio**

统一智能体配置与运营平台

Role 岗位

Prompt 规则

Skill 技能

Function 工具

Knowledge 知识

Data 数据

**Agent Runtime**

**Flow 模式**

确定性流程 + 动态对话

**Emergent 模式**

目标驱动 + 自主探索

状态管理 · 安全护栏 · 多 Agent 协作

Voice 语音

Chat 文本

API 服务

**Agent Analytics**

结果提取 · 质量评估 · 业务回写 · 持续优化

这套产品架构可以统一支持客服、销售、催收、回访、用户研究、市场调研、招聘访谈等不同场景。

最关键的五条设计原则是：

- **Role 定义 Agent 是谁。**
- **Prompt 定义 Agent 应该如何工作。**
- **Skill 定义 Agent 能完成什么任务。**
- **Function 定义 Agent 如何实际执行任务。**
- **Runtime 定义 Agent 在多大程度上可以自主决策。**

最终实现的不是一个更智能的聊天机器人，而是一个**可配置、可执行、可协作、可评估、可持续运营的数字员工平台**。

以上总结基于你提供的两份产品材料。产品功能与核心理念来自原文；技术选型、状态机、决策引擎、中心路由和融合平台架构是我根据材料推导的工程设计方案，原文未公开具体源码、模型供应商、内部编排框架及部署架构，因此不能将这些推导视为两家公司的实际技术实现。