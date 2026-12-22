---
title: 战斗逻辑与渲染的三层分离
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战建仓第二天，`445928b1`（5-28）用 50 文件把战斗逻辑按 Logic/Bridge/Render 三层迁入，同提交留下一个无场景冒烟脚本当验收。判断标准一条：没有 Cocos 场景、没有 cc.Node、没有 Prefab，逻辑层也要能实例化并跑 `tick(dt)`。

## 一、Manager 风格的旧战斗

旧项目（ClawHero）的战斗是 Manager 风格：MonsterManager 管刷怪、BulletManager 管子弹、DamageManager 管结算，规则写在 Frame 和 Component 脚本里，动画打点直接参与伤害判定。这种结构跑起来没问题，但规则没法离开编辑器验证，一场战斗能不能复现取决于帧率；改一个表现要动规则代码，改一条规则先过一遍表现依赖。towercar 的 skill 里至今留着这段历史的影子——Review 清单的第一条是检查逻辑类有没有直接操作 `cc.Node`、`FrameHelper`、`SoundHelper`。

5-27 吴戈飞建仓时只带入了通用框架，没有把旧战斗搬过来。第二天 JJ 的 `445928b1`（50 文件，+2952/-481）从旧项目迁战斗逻辑，规则进 `Game/Logic`，表现进 `Game/Render`，装配进 `Game/Bridge`。命名跟着职责换——`MonsterManager` 没了，选敌叫 `TargetRule`，伤害叫 `DamageRule`，子弹是 `BulletLogic`，推进权集中在一个入口：`CombatWorld.tick(dt, inputs)`。

## 二、一次迁移和一个冒烟脚本

三层边界写进了同一个 skill：Logic 不 import 任何 `cc.*`、Frame、资源、音效；Render 只消费逻辑输出的只读快照、事件和命令；Bridge 只做装配——持有 `CombatWorld`、收集输入、转发输出、管生命周期，不算伤害也不播动画。数据流单向：

```text
Frame/输入 → Bridge → CombatWorld.tick(dt, inputs)
  → { Snapshot, CombatEvent[], RenderCommand[] } → Bridge → Render
```

一是坐标：逻辑层不用 `cc.Vec2`，用自己的 `LogicVec2`，转换隔离在渲染适配层。二是随机：迁移第二天 `dbcf1844` 把 Logic 层的 `Math.random()` 全部换成 `MathUtil.random()`——`Math.random` 的种子没法控制，逻辑层要复现就得用可注入的随机源。

验收方式是同提交里的 `logic-smoke.ts`：不进 Cocos 场景，直接 `new CombatWorld`，空输入跑 40 帧 `tick(1/30)`，断言六种战斗事件都出现过、怪的血量确实掉了：

```ts
const world = new CombatWorld(CombatConfigBridge.createSmokeConfig());
let lastResult = world.tick(1 / 30, []);
for (let frame = 0; frame < 40; frame++) {
    lastResult = world.tick(1 / 30, []);
    for (const e of lastResult.events) eventTypes[e.type] = true;
}
assertTrue(!!eventTypes[CombatEventType.AttackStarted], "AttackStarted event missing");
assertTrue(!!eventTypes[CombatEventType.BulletHit], "BulletHit event missing");
assertTrue(monster.hp < monster.maxHp, "monster hp should be reduced");
```

渲染层的空实现 `NullCombatStageView` 只有 25 行——接口存在，就是为了"删掉渲染，Bridge 依然能驱动 Logic 跑完一局"。今天 Logic 层 177 个文件，`git grep` 里面没有任何 `cc.*` 和 FrameHelper 引用，检查方式就是一条 import 搜索。

## 三、同一段逻辑长成了模拟器

冒烟脚本在 7-21 被删掉，删它的提交 `5ec5db55` 同时新建了 `packages/combat_simulator`——战斗模拟器。`ChapterCombatSimulationRunner` 直接 import 同一个 `CombatWorld`，用 `SeededRandom` 往 `config.randomSeed` 注入种子：同 seed 跑出同一局战斗。这套规矩后来直接长了用途：批量 seed 跑章节、统计通关率和承伤曲线，用的全是玩家手里那份战斗代码。

固定步长在这个链条里是前提。Glenn Fiedler 在 Fix Your Timestep! 里的理由是固定 dt 才能保证"exact reproducibility from one run to the next given the same inputs"，渲染帧率和模拟帧率要解耦——渲染器"produces time"，模拟器按离散的 dt 步长"consumes it"。towercar 的 `tick(1/30)` 加上倍速在进逻辑层前折算成 `logicDt`，就是这条做法的落地。

三层结构对应的老原则也在这。Wikipedia 对 MVC 里 Model 的定义：它是"the application's dynamic data structure, independent of the user interface"，直接管理应用的数据、逻辑和规则；View 只负责把 Model 渲染出来。1980 年代 Smalltalk 定下的分工，放到游戏战斗里就是 Logic/Snapshot/Render 的关系——区别只在游戏多了一层 Bridge 替代 Controller 做装配，和多了一条"快照 + 事件 + 命令"的输出契约。

## 心得

这层分离的账要算长期的。迁移当天多写的 smoke 脚本和 Null 视图，两个月后变成了模拟器和批量 seed 回归；当天的 import 禁令，变成了每次 Review 一条 grep 就能验的边界。反过来也一样：只要规则还混在 Frame 里，就做不出模拟器。给新项目起战斗骨架时，先做的一件事就是让逻辑层能脱离场景跑起来。

## 参考

- [Gaffer On Games — Fix Your Timestep!](https://gafferongames.com/post/fix_your_timestep/)
- [Wikipedia — Model–view–controller](https://en.wikipedia.org/wiki/Model%E2%80%93view%E2%80%93controller)
