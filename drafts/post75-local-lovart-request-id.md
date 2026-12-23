---
title: AI 生图客户端的请求 ID 设计
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队项目把 AI 生图封在一个 225 行的 Node 客户端 `client.mjs` 里（外加 83 行的收集器 `collect.mjs`），调内网自托管的 Lovart 设计站，出图按张计费。计费请求和普通 API 的区别全在失败处理上：POST 到达服务端而响应丢失时，重试就是二次扣费。这套客户端的全部纪律都围绕一件事——请求 ID。

## 一、计费请求否掉「失败就重试」的直觉

代理对着 HTTP 服务干活，失败重试是所有 HTTP 客户端的默认直觉。这套直觉对 GET 永远成立，对按张计费的 generate 一次都不成立——请求可能已经受理，只是响应没回来。`client.mjs:36` 的错误消息为此分成两套：GET 失败说「no generation was submitted」，mutation 失败说「admission may have succeeded. Query the recorded request ID before retrying. Never create a fresh ID just to recover a lost response」。受理与否只有服务端知道，客户端能做的是不替它做决定。

工具没有版本史可考古：2026-11-03 `95cdf2d4`「共享 Cocos UI 换肤 Skill 及 Local Lovart API 工具」一次入库 12 个文件 875 行，之后再没改过一行。SKILL.md 的禁止句就是它的事故档案，每条都堵代理真实会走的歪路：默认工作流是提交→等待→下载→检查→在当前聊天里展示，不是扔个链接走人，因为生成的 Markdown 文件不会在聊天里显示图；「`202` means accepted, not successful」，受理不是成功；本轮结束不许暗示后台会盯着——对话一轮结束什么都不会发生；声明新图完成前必须下载原图亲眼检查，不许拿合成占位图顶替。12-17 两笔生产提交（`d78208e5` 六张冒险背景和副玩法草丛、`a3ecad00` 六十一张 UI 图）里只有图片文件，工具稳定到一行没动——它扛的是真实计费产出。

## 二、提交前落盘 ID，收集只走 GET

第一条纪律：ID 在提交之前生成并打印。`call()` 对 generate/chat 这类操作，先取 ID、先写 stderr，再发请求（`client.mjs:203`）：

```javascript
if (["generate", "chat", "split-layers", "frame-pair"].includes(operation)) {
    if (!body) throw new ApiError("Body required.");
    const key = operation === "frame-pair" ? "pairId" : "requestId";
    body[key] ||= randomUUID();
    console.error(JSON.stringify({ [key]: body[key], projectId: params.id }));
}
result = await client.call(operation, params, body);
```

进程在网络上死掉，stderr 里也留着 ID。SKILL.md 把这条写成操作规程：「Persist IDs and exact bodies before a long-running request…supply that same ID for an uncertain retry」——不确定的重试必须复用原 ID，让服务端按 ID 识别为同一请求。

第二条纪律：六连发的 mixed6 不给每个请求单独掷随机 ID，requestId 从 batch-id 派生（`client.mjs:114`）：

```javascript
return Array.from({ length: 6 }, (_, i) => {
    const index = i + 1;
    const request = { ...body, requestId: batchId.slice(0, -1) + (parseInt(batchId.slice(-1), 16) ^ index).toString(16),
      provider: index > 4 ? "cliproxy-gemini" : "cliproxy-openai",
      candidate: { batchId, index, count: 6 } };
```

batch-id 是调用方传入的稳定 UUID，末位与序号异或，同一 batch-id 永远派生同一组 requestId。提交循环先打印全部六个 ID 再逐个发（`client.mjs:188`），任何一个失败立即停止并抛错：「Batch stopped; preserve batch ID and body. Query admitted/uncertain IDs; no automatic retry.」异常 details 里带已受理列表和不确定的那个 ID（`client.mjs:196`）——半途失败时查得到、猜不着。

第三条纪律在收集器文件头：`collect.mjs:9` 一行注释立约「GET-only collection: server jobs and provider calls are never modified.」轮询只读、下载只走 GET；写文件用 wx 标志不覆盖，本地已有同名但字节不同的文件直接报错「Local output already exists with different bytes; original was not overwritten」。轮询超时报 408（`client.mjs:106`）：「Polling deadline reached; job was not cancelled or resubmitted.」——超时既不取消也不重提，等下一轮拿记录的 ID 继续查。报告恒带 `requiresVisualInspection: true`：机器只保证字节落地，图好不好要人看过才算数。

## 三、成熟项目把受理和结果拆成两笔请求

ComfyUI 的队列就是这么接客户端的：POST /prompt 允许请求自带 prompt_id，缺省时服务端 mint 一个（`prompt_id = str(uuid.uuid4())`），带了则 `validate_job_id` 校验 UUID 格式，非法返回 400 `{"type": "invalid_prompt_id"}`。受理即返回 `{"prompt_id": prompt_id, "number": number, "node_errors": ...}`——只有 ID 没有图；结果走只读的 GET /history/{prompt_id}。受理和结果天生是两笔请求，丢响应拿 ID 查。

InvokeAI 把幂等做进批量入队：enqueue_batch 带 idempotency key，重复提交返回已定案的收据——「A repeat with the batch's idempotency key returns the key's settled receipt as it is」；replay_enqueue 明确「Never admits items: unlike a repeat of the enqueue, a receipt collected meanwhile cannot let the batch in a second time」；容量装不下时由 all_or_none 参数决定装多少算多少还是全不放，get_batch_status 按 batch 查进度。和 mixed6 同构：稳定 ID、失败即停、按查不按提。

反例是 AUTOMATIC1111 的 text2imgapi：生成在 `with self.queue_lock:` 里同步跑完，base64 图片直接塞进 HTTP 响应。没有 ID 可查、没有 GET-after——响应丢了，算力照样花掉，却没有任何凭据留下。受理和结果挤在同一笔请求里，就是没有请求 ID 纪律的样子。

## 心得

提交前打印 ID，是把「万一崩了」提前变成「崩了也能查」——事后不可能补救的事，只能在事前留下凭据。禁止句比功能贵：功能让顺利的调用成功，禁令让失败可解释、可恢复。

## 参考

- [Comfy-Org/ComfyUI — GitHub](https://github.com/Comfy-Org/ComfyUI)
- [invoke-ai/InvokeAI — GitHub](https://github.com/invoke-ai/InvokeAI)
- [AUTOMATIC1111/stable-diffusion-webui — GitHub](https://github.com/AUTOMATIC1111/stable-diffusion-webui)
