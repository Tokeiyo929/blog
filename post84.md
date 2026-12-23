---
title: 云存档上传节流：300 秒盲心跳、事件驱动合拍与后台冻结补传
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队的云存档最初不是被「设计」出来的，是被定时器代管的。11-09 `953e1d97` 接微信端云存档时，上传入口只有一句裸调用：

```text
this.schedule(()=>this.save(),10);this.schedule(()=>{void this.cloud?.flush();},300);
```

每 300 秒到点，无差别 flush 一次。11-12 `19559399`「Android云存档」把这句抽成了正式成员（当时行号 229，按提交内文件）：

```text
private serverCloudInterval=300;
private flushCloud=():void=>{void this.cloud?.flush();void this.serverCloud?.flush();};
```

触发频率从字面量升级成了可配置（`config.syncIntervalSeconds??300`），但「到点就看一眼、不看变化」的形状没变。这套心跳跑了将近一个月，直到 12-09 `e89dfc3e`「upload rewards and progress with one-minute throttling」把它整个拆掉——原因不是心跳慢，而是心跳答不上三个业务问题。

## 一、心跳答不上的三个问题

**第一个：该什么时候存？** 心跳模式下业务代码不知道也不需要知道——所有变化都等下一次到点。代价在奖励上最明显：玩家拿到大额奖励后紧接着断线或退游戏，这次变化要等满下一个 300 秒才有机会上云。本地有 `onHide` 兜底（隐藏前强推一次 flush），但强推没有频率概念：玩家反复切后台看广告，每次 `onHide` 都是一次真实写请求窗口，写端虽然能跳过内容未变的请求，频率底线完全交给调用方的自觉。

**第二个：后台期间发生了什么？** 小游戏切后台后 JS 定时器不再可靠。Chrome 88 起对隐藏页面的定时器做了强节流，官方博客的原话是「the browser will check timers in this group once per minute」，且适用条件包括「The page has been hidden for more than 5 minutes」——更保守的 WebView 干脆冻结。旧版只有 onHide 这一脚油门没有再启动的钩子：回前台后要等满下一个完整周期才可能 flush，心跳本身就是那段被冻结的时间。

**第三个：两个触发撞在一起怎么办？** 这一条旧版甚至问不出来——它没有「触发」的概念，只有到点。上线奖励结算和关卡进度在几秒内先后变化时，唯一行为是等心跳把两者合并成一次；没有把「紧急的」提前的通道，也没有保证「已排的」不被挤掉的说法。

要回答这三个问题，得把「上传」从定时器的默认职责里拿回来。

## 二、事件驱动调度器

12-09 的重构把职责切成三层：**业务只声明何时有变化，调度器决定何时写，写端守住频率底线。**

业务层的约定窄到只有两个字面量（`RumbleCloudSave.ts:11`）：`CloudSaveTrigger='reward'|'progress'`。奖励结算、日常领取、任务奖励存 `reward`，其余持久化检查点存 `progress`。测试里钉了一份白名单反向清单（`tests/cloud-save-scheduling.cjs:188`）：纯埋点、红点、普通背包落盘一律不得触发云上传——触发枚举的价值不在它有几种，在于每一路调用都要显式选边。

调度器核心是 `scheduleNext()`（`RumbleCloudSave.ts:155`），三条规则：

```text
const now=this.schedule.now(),earliest=this.lastUploadAt===null?now:this.lastUploadAt+CLOUD_SAVE_MIN_INTERVAL_MS;
const at=this.requested?Math.max(now,earliest):Math.max(earliest,now+CLOUD_SAVE_AUTO_INTERVAL_MS);
```

第一，**最小间隔 60 秒**（`CLOUD_SAVE_MIN_INTERVAL_MS`）对任何触发生效，计算基准是上次真实上传时刻，不是请求时刻。第二，**业务请求不滑动**：合拍目标定为「本批请求最早那个 + 60 秒」，之后来的新请求只改标记不改时刻（`Math.max(now,earliest)` 里 `now` 几乎总是小于 `earliest`）——奖励和进度连发只换来一次上传，且时刻不被后续请求推远。第三，无人请求时的自动心跳改成 5 分钟一次（`CLOUD_SAVE_AUTO_INTERVAL_MS`），它存在不是为了兜业务，是给「什么都不发」的场景一个低频底线。

写端 `flush()`（`:200`）不是服务的，是守门的：进门前再查一次最小间隔（`:208`），到点太早就把请求改约到最近可写时刻而不是直接丢弃；上传落地才更新 `lastUploadAt`（`:229`），任务收尾时重新排程（`:216`）。这层重复检查不是防御性冗余——触发端的 `scheduleNext` 和写端之间隔着时间窗口，窗口两侧用同一条规则各判一次，判断结果才可信。

后台问题的答案是 `resume()`（`:149`）：

```text
resume():void {
    if(this.requested||this.timerAt!==null&&this.timerAt<=this.schedule.now())void this.flush();
}
```

回前台时检查两件事：有挂起的业务请求，或者已经排好的定时器此刻早已逾期（被冻结过的典型特征）。两者满足其一就立即补传——挂起请求在冻结期间收下，交付推迟到前台。`RumbleGame.ts` 把它挂回 `onShow`（`:367`/:368），心跳时代「隐藏前一脚油门、回前台干等一个周期」的断档就此闭合。

失败路径也有明确分工，测试逐条钉住（`tests/cloud-save-scheduling.cjs:113`/:126/:132）：请求结果模糊（超时、连接断开）时用同一个 key 原样重试，服务端按 key 幂等去重；普通失败不消费这个触发，退回 5 分钟自动重试；冲突（云端 revision 与预期不符）则取消一切自动上传，`reward` 级别的触发也不得绕过——节点冲突时继续写只会把错误固化。

## 三、成熟参考方案

这套规则逐条对照下来，其实是两个成熟机制在云存档场景的组装。

lodash 的 `throttle` 文档注释把节流语义写成了标准答案：「Creates a throttled function that only invokes `func` at most once per every `wait` milliseconds. The throttled function comes with a `cancel` method to cancel delayed `func` invocations and a `flush` method to immediately invoke them」——至多每 `wait` 毫秒一次、配对 `cancel` 与 `flush`。它还专门注明尾沿触发的条件：「func is invoked on the trailing edge of the timeout only if the throttled function is invoked more than once during the `wait` timeout」——等待期内只被调用过一次的请求，没必要等尾沿。本仓库「合拍不滑动」正是这个语义的显式版本：首批请求定时刻，后续请求只登记；`flush()` 直接调用的语义（立即触发一次、不重置计时）也被原样保留在写端。

后台定时器的不可靠，Chrome 官方博客给出了量级：Chrome 88 起「Chrome 88 (January 2021) will heavily throttle chained JavaScript timers for hidden pages in particular conditions」，条件之一是页面「hidden for more than 5 minutes」，节流后的行为是「the browser will check timers in this group once per minute」。浏览器至少保证每分钟醒来一次，小游戏的 WebView 连这个保证都不给。这个量级差距就是 `resume()` 不能省的原因：任何依赖后台定时器交付的请求，都必须有一个回到前台时的补检机制。

回头看这条链：11-09 的心跳没有错在「简单」，错在让定时器替业务回答了「什么时候存」；11-12 的抽方法没有错在「重复」，错在把同一个答案誊抄得更正式。12-09 拆掉的不是一个定时器，是一份职责错位——变化该由业务声明，时刻该由调度计算，底线该由写端把守。

参考：lodash [throttle.js 源码注释](https://github.com/lodash/lodash/blob/4.17.21/lodash.js)（`_.throttle` 文档段）、Chrome 开发者博客 [Intensive JavaScript timer throttling in Chrome 88](https://developer.chrome.com/blog/timer-throttling-in-chrome-88/)。
