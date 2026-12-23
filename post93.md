---
title: 胜利结算解耦死亡动画：先落账、0.5 秒固定延迟与幂等双守卫
category: sdk
date: 2026-12-23
project: 炮塔大作战
---

炮塔大作战里打完 Boss，胜利结算偶尔就是弹不出来。追下去发现这不是一个孤立 bug，而是一段顺序押错了的代码：10 月底的一次 Boss 死亡表现改造，把「等死亡动画播完」接进了胜利结算链，结算从此挂在一条自己并不保证走完的表现链路上。11 月的修复把顺序倒过来——先落账，展示走固定延迟，回调加双守卫。复盘结论一句话：结算的持久化和它的展示是两件事，谁先谁后不能颠倒；「等表现完成」只能影响表现，不能影响数据。

## 一、问题现象：结算押在动画必播完上

`f77b51e3`（10-26，boss死亡后结算游戏）给 Boss 引入延迟死亡表现：Boss 死后 view 不立刻回收，走完死亡动画再回收。为了让结算等这个表现完成，`onLevelPass` 接上了 `waitForDeferredDeathAnimation`（`EntityViewManager.ts:178`）：`deferredDeathStates` 里只要有任意一个实体还处于 `"pending"`，就把回调压进 `deferredDeathWaiters` 数组（`:61`）返回 true，结算展示转为等待；`false` 才直接展示。

问题在于 flush 的条件。`flushDeferredDeathWaiters`（`:447-451`）在整个类里只有一个传递点：作为死亡动画结束的回调参数传进 `playDeathAnimation`（`:245`），而那个回调第一行是守卫：`if (!this.dyingViews[entityId]) return;`（`:240`）——view 一旦被提前移除，回调直接短路，waiters 永不 flush。结算的正确性押在「动画一定播完并 flush」上，而动画链路自己并不做这个保证。测试名把缺陷写得很直白：`Boss 1001/1004/1005 × 选卡/复活/设置 暂停且死亡动画永不结束，先持久化再固定延迟展示`——九个复现组合全是「结算期间战斗被暂停、动画走不完」的形态；具体是哪条断点在实战命中，修复时没有逐条定论，能确定的是等待方把一切都赌在了对方身上。

中间还有一次值得记的演进：`b77fcfc9`（11-05，战车死亡结算）在失败路径（`onLevelFail`）套了同款「等特效再结算」，但先意识到回调串扰的风险，加了 `reviveRequestVersion` 版本号，回调闭包里 `version !== this.reviveRequestVersion` 就过期掉——这个机制后来救了胜利路径。

## 二、解决方案：先落账，再定时展示，回调双守卫

`255ec5b3`（11-19，死亡结算，38 行 + 48 行测试）做了三件事。

**第一，先持久化。** `showBattleResult` 里 `endCombat`、发奖、进度写入、`battleReceipt` 全部先完成，这些动作与任何动画、任何暂停状态无关。代码注释把设计意图写成了原句：「发奖已持久化；短延迟只控制展示，不依赖死亡动画或战斗暂停状态。」数据落账从此只依赖一次胜利事件本身。

**第二，展示与动画解耦。** `onLevelPass`（`GameFrame.ts:555`）里整段等待被删掉，改为 `scheduleOnce(display, VICTORY_RESULT_DELAY)`（`:675`），常量 `VICTORY_RESULT_DELAY = 0.5`（`:42`）——0.5 秒固定延迟，只控制「什么时候弹结算面板」，死亡动画退回纯背景表现。动画播完与否、何时播完，都不再是结算链的输入。顺带一提，`waitForDeferredDeathAnimation` 这套机制至今还留在库里——`deferredDeathStates` 仍控制着 Boss 死亡快照的保留与回收时序——只是胜利结算不再等它——修复后全库搜索确认，这套等待机制已经没有调用方。

**第三，回调幂等双守卫。** 展示回调 `display`（`:670-675`）进入时先验两件事：`this.settlementDisplayCallback !== display`（回调身份）或 `this.battleSettlementId !== settlementId`（事务 ID），任一不匹配直接 return。两次守卫叠起来，`scheduled()` 连调两次也只弹一次面板。配套的 `cancelSettlementDisplay`（`:678-681`，`unschedule` + 置 null）挂在 `resetBattleSession`（`:297`，换局）和 `onHide`（`:306`，页面隐藏）两处；`onBtnSetting` 加双向守卫——入口 `resultShowing` 直接 return，`showFrame.then` 回调里再补一次，把结算后残留的设置面板主动收掉。最后是复活面板的悬空回调：`showBattleResult` 里 `this.reviveRequestVersion++`（`:622`），复用失败路径的版本号机制，把所有 pending 的复活 complete 一次性过期。

测试断言链把这层顺序钉死了：`waitForDeferredDeathAnimation() { throw Error('settlement must not wait for animation'); }` 证明等待路径不可达；先断言 `endCombat` 已执行（`ended === 1`）、背包奖励到账、进度落库、`receipt.isVictory === true`；再连发 `onLevelPass`/`onLevelFail`/`onBtnSetting` 三个事件，断言余额一分不变——重复触发是幂等消费。

## 三、成熟参考方案

SQLite 的 WAL 模式是这个顺序的教科书答案，原文写道：「A COMMIT occurs when a special record indicating a commit is appended to the WAL. Thus a COMMIT can happen without ever writing to the original database.」提交事实先以追加方式落进 WAL，主库页面的更新（checkpoint）之后才发生——落账与展示顺序同构：先把「胜利已经发生」写成不可变事实，展示只是事后读账本。

RFC 9110 §9.2.2 给幂等下了定义：「A request method is considered "idempotent" if the intended effect on the server of multiple identical requests with that method is the same as the effect for a single such request.」它同时指出，可以自动重试的前提是「重复不改变结果」。双守卫里的事务 ID 判断正是这个前提的代码形态：`battleSettlementId` 在真正换局时才更换，同一局内无论事件重复多少次，消费端都能识别出「这是同一笔账」。

React Hooks 文档对悬空回调的处理是同族答案：「Every effect may return a function that cleans up after it.」「React also cleans up effects from the previous render before running the effects next time.」——清理要么显式发生（`cancelSettlementDisplay`），要么随下一轮生命周期过期（`reviveRequestVersion++`）。三种实现指向同一纪律：回调要么被取消，要么被身份校验拒绝，不存在跨生命周期的悬空执行。

参考：SQLite [Write-Ahead Logging](https://www.sqlite.org/wal.html)、RFC 9110 [§9.2.2 Idempotent Methods](https://www.rfc-editor.org/rfc/rfc9110#section-9.2.2)、React [Using the Effect Hook](https://legacy.reactjs.org/docs/hooks-effect.html)。
