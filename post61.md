---
title: 新手引导系统的解耦实现
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 10-15 用 `b4a2cd6a` 落地 72 文件的新手引导，10-16 `16ba34f0` 在 GameStage 补上通用只读查询，10-19 `8692d943` 把规范写进 skill。引导侧只消费中立事件和只读查询，战斗代码不含引导分支。

## 一、引导逻辑长在战斗系统里

旧引导把判断挂在状态上：靠 `StageModel.isFirstEnter()` 推断是不是第一次进关卡，再在 `GameStage`、战斗系统和 Frame 里开专用分支——这一步高亮空投箱、那一步锁住瞄准、另一步改选卡候选。步骤本身还和 TowerWar 强耦合：拖塔、拖地基、按 `round`/`cardIndex`/`exCards` 指定选哪张卡。加一步引导就要改一次战斗代码，战斗结构一变引导步骤先失效。

`b4a2cd6a` 先把引导资源整体搬进独立 `Guide` bundle（`assets/Guide`），首版就是 72 文件、5803 行：一个 `GuideFrame` 管遮罩/手指/输入区域/专用摄像机，一个 `GuideStep` 基类管生命周期，一个 `GuideGroup` 顺序编排，加 7 个可复用步骤。Level1 被拆成 8 步——屏蔽输入、拖准星、空投箱、选卡、英雄箱、换楼层、切主攻手、等结算——每步是一个类，不是一段散落在战斗代码里的 if。

## 二、战斗层只留中立事件和只读查询

取数是难点：引导要拿到战斗事实，又不许改战斗代码。

`16ba34f0` 在 `GameStage` 加了一批通用只读接口：`getCurrentCombatSnapshot()` 给快照、`getEntityViewNode()` / `getEntityVisualNodes()` / `getEntityInteractionNode()` 分别给表现节点、分层后的可视节点、真实命中节点、`getManualAimFloorId()` 和 `selectManualAimFloorById()` 给当前楼层的查询与受校验切换。接口名和参数里没有 guide，返回的是实体和节点数据；"空投箱实例在哪、能不能点"由步骤自己从快照判断。

事件侧，`GuideHelper` 集中监听 `CoreEvent.CombatEventDispatched`，缓存适合引导消费的记录；步骤用 `consumeCombatEvent(predicate)` 按 `sdbId` 这类通用字段取，记录带 `receivedAt`，能算"事件发生后 3 秒"而不是从步骤启动重新计时。`sdbId` 判断"是什么"，`entityId` 判断"是哪一个实例"，不加 `obstacleId` 这种单用途字段。于是 `GameStage` 里没有一行引导分支。

剩下的约束都在 guardrail 里：

- `GuideStep` 必须可取消。事件、计时器、update 回调统一走基类的 `onEvent`/`onceEvent`/`delay`/`listenUpdate` 注册，`cleanup()` 一次回收；不用固定延时代替状态确认。
- 暂停用独立 `CombatPauseReason`，每个步骤自己申请、自己在 `cleanup()` 释放，不直接切全局时间，也不无条件恢复——避免覆盖别的系统持有的暂停。
- 高亮用 `GuideFrame` 的专用 Camera 同步目标 Camera 后渲染 RenderTexture，不把节点复制到引导层；触摸区域按逻辑节点算，高亮按真实渲染节点算，选卡列表走 `LayoutItem.getVisualNodes()` 取被分层换父级的真实节点。
- 入口由 `Group.entryMode` 决定（`DirectGame` 直接进关卡 / `MainFrame` 走主界面），`GameMgr` 只问 `GuideHelper.getNextGuideEntryMode()`，不再靠 `isFirstEnter` 推断；`isGuideEnabled` 是总开关，关掉时不加载、不缓存、按正常入口走。
- 引导 ID 发布后不变，完成状态交给 `GuideModel` 持久化；旧 ID 不再拿来指代另一个引导。

skill 里专门留了一条：不要恢复 TowerWar 那套强耦合步骤——`GuideStepDragTower`、`GuideStepDragFoundation`、选卡的 `round`/`cardIndex`/`exCards` 都列在禁止清单上。规范写进 `.agents/skills/towercar-guide-system`，和代码一起进仓。

## 三、解耦不是游戏圈的发明

Martin Fowler 在 Feature Toggle 一文里主张把 Toggle Point 放在 edge，理由是它"keeps fiddly conditional toggling logic out of the core of your system"。引导分支正是这类条件逻辑：放在 `GameStage` 里会渗进战斗核心，挪到 `Guide` 层、让战斗层只暴露中立接口，就把这层判断挡在了外面。`isGuideEnabled` 总开关对应文中的 Ops Toggle / kill switch，关掉时引导不加载、不缓存事件、按 `MainFrame` 入口进游戏。

再看控制反转。Wikipedia 对 IoC 的定义是"the flow depends on the object graph that is built up during program execution"，对象通过抽象交互、运行时绑定。引导和战斗之间，战斗不调用引导，引导通过 `CoreEvent.CombatEventDispatched` 和 `getCurrentCombatSnapshot()` 这类抽象被动取数；两边独立开发、靠接口协作，谁也不需要认识谁的内部。

## 心得

这套引导改动集中在三个地方：入口判断从 `isFirstEnter` 换成 `entryMode`，战斗层开放通用只读接口，高亮改用专用 Camera 而不复制节点。可取消和暂停所有权决定中途退出时战斗能否恢复正常，这两条比步骤本身更值得先定下来。

## 参考

- [Martin Fowler — Feature Toggles (aka Feature Flags)](https://martinfowler.com/articles/feature-toggles.html)
- [Wikipedia — Inversion of control](https://en.wikipedia.org/wiki/Inversion_of_control)
