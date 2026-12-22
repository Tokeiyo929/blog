---
title: 肉鸽词条系统与武器 Skill 基类演进
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 6-26 一天之内删掉两个武器专属 Skill 类、新增派生伤害字段，9-28 又把伤害结算改成加法池。这套词条系统的形态基本是被 127 条词条逼出来的，不是先画好的架构图。

## 一、专用 Skill 类先立后破

最早的词条是一把武器一个类：`Skill_BlowdartDoubleShot`、`Skill_BlowdartRapidFire`，逻辑直接写在类里，param 一拆就完事。6-26 修「额外子弹 skill」时顺手把它们删了，换成通用的 `Skill_AttackCountBulletSequence`——吹箭的连射、机枪的追加弹、战锤的二次打击，用同一类加不同 param 表达。仓库里那条实现指南把替换条件写得很死：触发时机、冷却/计数、延迟队列、伤害 key、表现命令全部一致才许替换，`Skill_BulletCountDamage` 只表达「本次攻击追加子弹」，带冷却的连射不能拿它凑。

真正的坑在伤害侧。AttackData 只有一个 `damage` 字段，技能钩子各改各的：`damageData.damage *= 1 + ...` 满天飞。9-28 的提交说明把问题列得很直白——普通增伤、标签增伤、持续升温和目标承伤分别乘算，派生伤害还会继承已结算的加成：核弹爆心词条先乘过一次 45%，爆炸溅射 `clone()` 下来再乘一遍，同一发核弹的伤害被放大两次。

## 二、词条落表，伤害进池

演进收敛成两层。规则层是 abstract Skill 加一组钩子：`onAttack` 改攻击计划，`onBullet` 给子弹带标记，`onDamage` 按目标改倍率，定时爆发和持续状态走 `logicUpdate`。`isEmitterMatched` 和 `isAttackDataMatched` 做守卫，词条挂在哪把武器上由表说了算。配置层是 Rogue.json 一行一条：`class` 指向 Skill 类、`param` 传参、`target` 限定武器、`pre` 前置、`over` 覆盖。现在 127 条词条配 7 把武器，靠 69 个 Skill 类，其中被引用最多的是 `Skill_Damage`——21 条词条共用这一个类。

派生伤害和特定对象伤害分别这么处理。派生伤害不再手写 clone 五行，改成显式声明：

```ts
const shockData = data.cloneDerived({
    targetEntityId: target.id,
    damagePercent: Number(data.getKey(AttackDataKey.GroundRollingShockDamagePercent)),
    addKeys: [AttackDataKey.GroundRollingHitDerivedDamage],
    removeKeys: [AttackDataKey.GroundRollingFirstHighBlockPercent],
});
```

`addKeys` 打上派生标记，伤害链看到它就不再触发「命中派生伤害」类词条，递归被表语义挡住；`removeKeys` 把只属于第一段碰撞的规则摘掉。「对某类目标增伤」则用目标标签匹配：`param="20,tags:highBlock|boss"`，`Skill_TargetTypeDamagePercent` 在 `onDamage` 里查 `target.hasCombatTag(...)`，中签才 `addDamageBonusPercent`。

伤害口径本身也换掉了：乘算改写成两个加法池，`eventDamageBonusPercent` 收本次事件内的所有增伤（爆心、标签、承伤），进伤害链前一次乘算；`runtimeDamageBonusPercent` 收词条挂载期的常驻加成。派生事件的池子归零重开，不再继承母伤害结算过的加成。9-24 武器公式同步改成 `atk = carAtk * ratio% + fixedAtk`，品质成长从纯比例改成比例加固定值，低等级武器终于不会一成长就百分百跟车走。

## 三、Epic GAS、Dota 2 与 Risk of Rain 2

这套钩子结构在 Unreal 的 Gameplay Ability System 里有完整对应：GAS 用 Ability、GameplayEffect 和属性集把「技能改属性」的路径全部收口，官方文档明确它面向 RPG、动作冒险和 MOBA 这类数据驱动项目。我们的 `onAttack/onBullet/onDamage` 是它的轻量版——钩子少，但「规则只能从这几个口子进」的原则一致。

伤害叠加口径，成熟游戏都写进文档。Dota 2 Wiki 写明魔法抗性各来源「stack multiplicatively」，30% 和 40% 抗性叠加是 `0.7 × 0.6 = 0.42`，乘算衰减是刻意设计；Risk of Rain 2 给每个物品标注 Stack Type——Linear、Hyperbolic、Exponential——每个物品自己声明叠加规则。我们的加法池等于给词条声明了「事件内相加」这一种口径，关键是写死口径，让所有实现遵守。

## 心得

这套系统最重要的产出不是那 69 个类，是一份随提交演进的总入口文档。新词条先查表里有没有同类词条，能复用就不建类；替换专用类前逐项核对等价性；删类必须连注册和白名单一起清干净。词条系统做烂的标志是同类逻辑出现第三种写法——每加一把武器都能引出一种。
