---
title: 自托管设计站的 REST 客户端实现
category: "[代码解析]"
date: 2026-12-22
project: 地球防卫队
---

地球防卫队的 AI 换肤跑在内网自托管的 Lovart 设计站上，`ui-workspace/reskin/registry.json` 里 344 个生成请求、422 份 sha256 记录，全部出自一个 225 行、零依赖的 `client.mjs`（`.agents/skills/local-lovart-api/scripts/`）。图像生成按次扣费，这篇讲它怎么保证不重复扣费——不丢图、不轻信模型输出，后文各自有份。

## 一、202 不是成功：会扣钱的接口翻在哪儿

网页版生成没问题，换成 agent 直接调接口，坑全在"钱"上。POST 生成请求后网络超时，结果是不确定的：请求可能已经受理、正在扣费。此时最直觉的重试就是灾难——同一批任务被受理两次，扣两次钱。`SKILL.md` 里那句话就是这条禁令的化身："query the recorded request ID before retrying. Never create a fresh ID just to recover a lost response."

第二个坑是状态误读。接口返回 `202` 只代表已受理排队，agent 拿到 202 就宣布"图已生成"是常态翻车。第三个坑在交付端：collector 落盘的是服务器路径上的 Markdown 文件，agent 以为"写完文件"就完事，结果聊天窗口里一张图都没有——只有把"感叹号加方括号候选编号加本地绝对路径"的图片语法真正写进回复，人才看得到图。

## 二、225 行的四道防线

**第一道：requestId 幂等，失败不换 ID。** 服务端约定"同一 requestId 即使 body 不同也返回原任务"（workflows.md），客户端把这条语义焊死在错误消息里：

```javascript
} catch {
  throw new ApiError(method === "GET"
    ? "GET network/timeout/redirect error; no generation was submitted. Resume reading with the same project and task IDs."
    : "Network/timeout/redirect error; admission may have succeeded. Query the recorded request ID before retrying. Never create a fresh ID just to recover a lost response.");
}
```

错误消息本身就是使用说明：POST 失败后的正确动作是拿已记录的 ID 去查，而不是新建 ID 重发。批量生成 `mixed6`（2 次 gpt-image-2 + 2 次 gpt-image-1.5 + 2 次 Gemini）在第一个 HTTP 错误处停下，把已受理和不确定的 ID 原样报出来，六个子请求的 ID 由 batchId 末位异或派生——提交前就打印到 stderr，超时后靠它找回：

```javascript
const request = { ...body, requestId: batchId.slice(0, -1) + (parseInt(batchId.slice(-1), 16) ^ index).toString(16),
  provider: index > 4 ? "cliproxy-gemini" : "cliproxy-openai",
  candidate: { batchId, index, count: 6 },
  seed: body.seed === undefined || body.seed < 0 ? -1 : (body.seed + index - 1) % 2147483648 };
```

**第二道：collect 只 GET。** `collect.mjs`（83 行）从头到尾不发 POST，超时也绝不重新生成。已下载的文件先比 sha256 才复用，字节不同直接报错不覆盖；只接受 `/outputs/` 前缀的 URL，模型文本里出现的任何外部链接一律拒绝下载。

**第三道：合约驱动，不硬编码接口清单。** 客户端不硬编码接口清单，启动时拉 `/api/openapi.json`，`list`/`describe`/`call` 三个命令全部从这份活合约派生，服务器还能在 JSON Schema 之外追加自己的校验。模型名、枚举值从不靠猜。

**第四道：交付闭环。** 默认流程是提交→等待→下载→检视→嵌图五步，manifest 里固定带 `requiresVisualInspection: true` 字段，提醒字节数组不等于图，agent 必须看过才能宣称完成。

这套防线在真实换肤里跑通了：11 月 24 日的"羊皮"改造用三个 skill 把游戏角色整体换成羊，产出落进提交 `60c66ce0`（reskin Douyin reward guides for sheep）；更早的 `25d7a70c` 补给/引导图换肤也走同一条链路。registry 里每个资产都记着 rawOutputSize（如 1774×887 原图裁到 76×76 画布）、sha256 和验收结论，可追溯到具体 generationId。

## 三、成熟参考方案

幂等这块，Stripe 的文档和我们语义几乎逐条对应：`Idempotency-Key` 请求头、密钥保留 24 小时、重放返回首次响应、参数不一致直接报错；连接错误时官方明确"结果视为不确定，先核对再重试"——和 client.mjs 对超时的处理是同一套话术。区别在重试策略：Stripe SDK 会在幂等键保护下自动重试，我们刻意不做任何 HTTP 自动重试，六个可能都扣费的请求，把不确定性暴露给 agent 停下来报告，比静默重发更安全。

自描述协议这块，MCP 规范里 `tools/list` 返回带 JSON Schema `inputSchema` 的工具定义、`tools/call` 调用，且要求"客户端必须把来自不可信服务器的注解当不可信输入""验证工具结果后再交给 LLM"——`list`/`describe`/`call` 三命令结构和"模型输出不可信"的下载白名单，都是这套思路在 HTTP 上的落地。没有现成先例的部分是混合批次的子 ID 派生和 sha256 复用规则，这是我们自己按"扣费不确定最小化"做的取舍。

遗留风险也有：服务端在另一台机器上，`data/state.json` 永远不作为接口替代品读；局域网 HTTP 下凭据被客户端硬拒绝（只允许 loopback），真要过网关就得配 HTTPS——这条至今没在本部署验证过。

## 参考

- [Idempotent requests（Stripe Docs）](https://docs.stripe.com/api/idempotent_requests)
- [高级错误处理：幂等性与网络错误（Stripe Docs）](https://docs.stripe.com/error-low-level)
- [Tools — Model Context Protocol 规范](https://modelcontextprotocol.io/specification/2025-03-26/server/tools)
