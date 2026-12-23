---
title: 埋点精简模式的放行门禁
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队 12-07 起小游戏端开局埋点整体停报，12-21 用四个提交 72 分钟恢复；第一版门禁把关卡表写死在代码里，43 分钟后口径一变即重写。门禁只验形状，口径进维度。

## 一、精简采集一刀切停了开局

自建埋点服务器的量随游玩时长线性涨，小游戏端并不需要每条都上报。0c207043 在 AnalyticsCore.ts 立了一套精简开关 `reducedGameTraffic`，小游戏实例固定打开（GameAnalytics.ts:120 硬编码 true），十类事件进了 `LOCAL_ONLY` 集合：本地照常记账，只是不再发给服务器。

```ts
const LOCAL_ONLY=new Set(['reward_result','balance_snapshot_part','balance_snapshot_complete','ad_entry_show',
    'shop_product_exposure','mode_entry_result','mode_start','mode_exit','ab_assignment','ab_config_result']);
// Some observers require prepared start/reward/snapshot records for their local transaction.
// Suppress delivery without turning an intentional omission into a failed game checkpoint.
```

停的是「交付」，不是「记录」：每局 mode_start 仍写进本地 outbox，同局次的流水配对、快照事务照常工作，服务器从此收不到。注释后半句是当时的设计底线——有意省略不能变成一次失败的游戏存档校验。mode_end 例外放行，但只放主线首通记录。这套取舍 12-07 看是合理的：开局没有报表需求，首通才是核心进度指标。代价两周后结账——运营要做 24/72 小时激活观察，观察窗定义为「含失败和中断前的开局」，服务器上找不到这些数据。

## 二、两版门禁的差别

12-21 14:18 第一版恢复（f5398278）：从 LOCAL_ONLY 摘掉 mode_start，新增 `isProgressStart` 门禁，发布点收窄成 `publish(reducedGameTraffic?(isProgressStart(start)?[start]:[]):[entry,start])`（RumbleMainAnalytics.ts:52）。观察窗只需要早期关卡，门禁于是把「前几关」写成常量：

```ts
// First nine main levels in BoulderWaveInfo, including runs that never finish.
const PROGRESS_LEVELS=[3,5,1];
export function isProgressStart(event:AnalyticsEvent):boolean {
    const p=event.properties;
    return event.event_name==='mode_start'&&event.platform==='mini_game'&&p?.mode_id==='main'&&
        typeof p.stage_index==='number'&&Number.isInteger(p.stage_index)&&
        typeof p.level_index==='number'&&Number.isInteger(p.level_index)&&
        p.level_index>=0&&p.level_index<PROGRESS_LEVELS[p.stage_index]&&p.first_clear_eligible===true&&
        typeof p.mode_run_id==='string'&&p.mode_run_id.trim().length>0;
}
```

15:01 运营口径升级成「所有主线章节按局上报」（b6f5cc6b），PROGRESS_LEVELS 当场作废——它编码的是关卡表 BoulderWaveInfo 的章节布局，表一改门禁就得跟着改。重写版把会变的领域知识全部移出：[3,5,1] 删除，激活口径 `first_clear_eligible===true` 降级成只验它是布尔值，关卡号原样上报，解释权交给报表端。门禁剩下的只有契约形状：

```ts
// Side modes carry their own start snapshots instead of main chapter and level fields.
export function isProgressStart(event:AnalyticsEvent):boolean {
    const p=event.properties;
    if(event.event_name!=='mode_start'||event.platform!=='mini_game'||
        typeof p?.mode_run_id!=='string'||!p.mode_run_id.trim())return false;
    if(isSideMode(p.mode_id))return !analyticsDictionaryIssue('mode_start',p,true);
    return p.mode_id==='main'&&
        typeof p.stage_index==='number'&&Number.isSafeInteger(p.stage_index)&&p.stage_index>=0&&
        typeof p.level_index==='number'&&Number.isSafeInteger(p.level_index)&&p.level_index>=0&&
        typeof p.first_clear_eligible==='boolean';
}
```

15:24 副玩法恢复上报（42a4ab92）：挑战、陨石、钻石雨、入侵的关卡字段各不相同，门禁不认识它们的字段名，只查字典里有没有这个 mode_id（isSideMode，AnalyticsDictionary.ts:370），字段合法性交给对应玩法的字典校验。15:30 补最后一道校验（ede7e84c）：钻石雨开局时扣票流水不得出现在 batch 里，延迟到结算由 `takeSettlementFlows` 取出，且流水上的 `mode_run_id` 与开局一致——开局和扣票是同一局的两半，靠局次 ID 绑死。产物级测试把微信和抖音的真实构建 chunk（`sheep`/`cgjh_douyin_ck`）分别载入 VM、stub 掉 wx/tt，断言 mode_start 进了上报批、mode_entry_result 没进。

## 三、成熟参考方案

OpenTelemetry 的采样规范里，「记录」和「导出」是两个独立决定：Sampler 返回三态之一——DROP（不记录）、RECORD_ONLY（记录但不打 Sampled 标记）、RECORD_AND_SAMPLE（记录并导出）。LOCAL_ONLY 集合就是 RECORD_ONLY 的手工版。规范还内置 AlwaysRecord 装饰器，原文说，它把被包装采样器的 DROP 决定转成 RECORD_ONLY，「让处理器看到所有 span，而不把它们发给导出器」（allowing processors to see all spans without sending them to exporters）——停交付不停观察，与 LOCAL_ONLY 注释是同一句话的两种写法。

JSON Schema 对这类校验的定义更直白：它是一种声明式语言，用来定义 JSON 数据的结构与约束（a declarative language for defining structure and constraints for JSON data）。验证器回答「这个文档合不合法」，字段含义、与别处数据的关系，从不在验证器的工作范围内。isProgressStart 终版验的就是这一列类型约束；哪关算激活进度，是 stage_index 维度上的报表问题。

## 心得

停报两周的教训不在「不该精简」，而在精简对象写的是事件名单而不是放行规则——名单好改，规则难改。恢复时第一版又把口径写进代码，43 分钟就报废。门禁是一种契约校验：它该记住的只有「什么样的 mode_start 是完整的」，每一局意味着什么，永远交给维度和报表。

## 参考

- [OpenTelemetry — Trace SDK: Sampler](https://opentelemetry.io/docs/specs/otel/trace/sdk/)
- [JSON Schema — What is JSON Schema?](https://json-schema.org/overview/what-is-jsonschema)
