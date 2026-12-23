---
title: 引导步骤的取消：cancelled 标志、四类资源登记与坏步骤放行
category: sdk
date: 2026-12-23
project: 炮塔大作战
---

炮塔大作战的引导代码 5-27 就进了仓库：`c22e7162` 的提交语写着「从之前的项目复制内容,将业务部分移除的初始版本」，整套 GuideStep/GuideGroup 是旧项目搬来的。10-15 `b4a2cd6a` 重写才算正式开工，一路迭代到 11-06 `1fbcb21c`。半年里暴露出的核心问题只有一个：引导步骤是异步流程——等节点出现、等玩家点击、等延时结束——而旧实现里没有「取消」。

## 一、没有取消的步骤只是一次性脚本

旧版 GuideStep 的等待全是计数轮询，五处 `for (let i = 0; i < 100; i++)` 一个模子，循环里没有取消判断，中途要重置引导，只能等 10 秒让循环自己跑完。延时更重：`delay()` 直接调 `cc.Canvas.instance.node.pauseSystemEvents(true)` 全局暂停系统事件压住输入，睡完再恢复——步骤内部的等待污染了整个场景。

收尾漏得更彻底：`cleanup()` 里 `this.frame.offUpdate(this.update, this)` 被注释掉，下一行调用的 `cleanpUpdate()` 是个不存在的笔误方法；`finish()` 没有 isFinish 守卫，完成两次回调就触发两次；GuideGroup 的 `nextStep()` 只做 `index++` 然后启动新步骤，上一步挂着的定时器和事件一个不回收。

当时这样也说得过去：搬来的代码是半成品（`b4a2cd6a` 的提交语就叫「新手引导半成品」），等待循环凑合能跑，取消的坑没人踩到就没人补——直到引导真要跑通的时候。

## 二、cancelled 标志与四类资源登记

重写后一个 `cancelled` 标志贯穿全部路径（`GuideStep.ts:19`），四类资源各自登记：隐藏的节点、绑的事件、定的时器、frame 的 update（`GuideStep.ts:12-15`），`cleanup()` 统一回收（`GuideStep.ts:137`）——恢复 active、逐个 off、clearTimeout、offUpdate，登记几份收几份。

取消沿 await 链传播靠 `delay()`（`GuideStep.ts:61`）：

```ts
protected delay(timeMs: number = 0): Promise<boolean> {
    if (this.cancelled) return Promise.resolve(false);
    return new Promise((resolve) => {
        const handle = setTimeout(() => {
            this.removeTimer(handle);
            resolve(!this.cancelled);
        }, Math.max(0, timeMs));
        this.timerHandles.push(handle);
    });
}
```

取消时立即 resolve(false)，正常睡醒 resolve(`!this.cancelled`)，每次 setTimeout 都登记进 timerHandles。基类等节点的循环写成 `while (!this.cancelled ...)` 里 `await this.delay(100)`（`GuideStep.ts:111`），每轮醒来先看标志；16ba34f0 里步骤子类的循环更直接——`if (!await this.delay(100)) return;`，挂着的 promise 落地就是 false，当场退出。完成与取消互斥：`finish()` 开头 `if (this.isFinish || this.cancelled) return;`（`GuideStep.ts:124`），`cancel()` 同样幂等（`GuideStep.ts:132`），先到的赢，后到的直接走。

组级两道保险。`init()` 进来先 `cancel()` 掉当前步骤（`GuideGroup.ts:22`）；`startNextStep()` 把 `step.start()` 包进 `Promise.resolve().then().catch()`，步骤抛异常时记日志、`step.finish(null, true)` 把整组按完成收尾（`GuideGroup.ts:87`）——坏步骤不会把玩家卡死在引导里。步骤向外部借的资源靠覆写 `cleanup()` 归还：瞄准引导的步骤在 cleanup 里 `releaseAimInputBlock` 并 `resumeCombat`（16ba34f0 引入），借的输入屏蔽和战斗暂停不还回去，场景就动不了。

## 三、成熟引擎把取消做进资源归属

0 A.D. 的教程系统把目标做成纯数据：一段说明文案、一个完成判定、若干触发事件处理器（`maps/tutorials/starting_economy_walkthrough.js`）。播放器 NextGoal 每进一个目标就重挂处理器：目标没写的触发事件一律 `DisableTrigger`（`maps/scripts/Tutorial.js`），组件层的 DisableTrigger 内部调 `cmpTimer.CancelTimer(triggerData.timer)`（`simulation/components/Trigger.js`）——换目标这一步同时完成处理器卸载和定时器取消，调用方不用自己清。

Phaser 把定时器回收绑在场景生命周期上。Clock 是场景插件，类头注释写着「The Clock is a Scene plugin that manages time and schedules Timer Events for its parent Scene. This means the Clock respects Scene pausing, time scaling, and shutdown lifecycle automatically.」；Clock 启动时给场景事件挂 `once(SceneEvents.SHUTDOWN, this.shutdown, this)`（`src/time/Clock.js` 的 start 方法），shutdown 把三个队列里的 TimerEvent 全部 destroy。定时器归场景所有，场景关了定时器就没了，不存在「忘了清某个 setTimeout」这类 bug。

两个方案和 GuideStep 的思路一致：取消不靠每个调用点自觉，靠资源归属方统一收口。

## 心得

引导步骤写了取消才算步骤，没写取消它只是一段会自己跑完的脚本。四类资源数组比逐个回忆「我调过什么」可靠，登记即回收，漏登记在 cleanup 里一眼可见。失败收尾比失败重试更诚实：步骤崩了就把组放行，别让玩家陪代码一起卡住。

## 参考

- [0ad — GitHub](https://github.com/0ad/0ad)
- [phaser — GitHub](https://github.com/phaserjs/phaser)
