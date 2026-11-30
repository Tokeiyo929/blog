---
title: 特效不播在逻辑层：Logic 只发命令，回收跟着挂靠关系走
category: "[代码解析]"
date: 2026-11-18
project: 炮塔大作战
---

炮塔大作战的逻辑层从不播粒子：命中、燃烧、拖尾、碎片各走各的 Manager，Logic 只往命令缓冲里写一行 RenderCommand。这条边界 5 月底立下，6 月底就逮住一个回收时序 bug。

## 一、挂靠节点先死，特效回收撞孤儿

边界是 5-28 战斗逻辑从旧项目迁移时（`445928b1`）一并立下的：`Docs/CombatWorld说明.md` 第 293 行写着「不直接播放动画、音效或粒子」，Logic 的表现输出只有 `RenderCommand`，第二天 `NullCombatStageView` 就跟上（`57b0d83f`）——无 Cocos 环境下特效请求发没发、发了几次，都是可断言的数据。6-25 给投石车词条加持续型燃烧特效（`48736825`）时，`EntityEffectManager` 把特效挂到 EntityView 子节点上，当时看是最省事的做法：挂上去自动跟随实体移动，Logic 不用每帧发位置。五天后 `a5ce4caf` 修一个回收时序 bug：`clearDynamic` 先清实体视图、后清特效，特效 `recycle` 时挂靠节点已经没了。挂在谁身上，就得先于谁回收——修复只是把 `entityEffectManager.clear()` 挪到 `entityViewManager.clear()` 前面，两行挪序。

## 二、四类特效四种生命周期，回收跟着挂靠关系走

命令是这个边界的全部具象。`RenderCommand` 是一个可辨识联合，Logic 能对表现层说的话全在上面：

```ts
export type RenderCommand =
    | { type: RenderCommandType.PlayAttackAnimation; entityId: EntityId; emitterId: EmitterId;
        targetEntityId: EntityId; angle: number; animationName?: string; speedScale?: number }
    | { type: RenderCommandType.SpawnBulletView; bulletId: BulletId; viewType: BulletViewKey;
        position: Vec2; angle: number; start?: Vec2; end?: Vec2; bulletTrail?: BulletViewKey }
    // ...
```

渲染层内部没有统一特效系统，四个 Manager 各配各的回收策略：

| 类别 | Manager | 回收时机 |
| --- | --- | --- |
| 一次性（命中/爆炸） | `EffectManager` | 播完回调 → clear → 入池 |
| 实体持续型（燃烧） | `EntityEffectManager` | duration 到期，重复请求只续期 |
| 子弹拖尾（真粒子） | `BulletViewManager` | `stopSystem()` 后等残粒消散 |
| 碎片飞溅（伪粒子） | `SplashParticleManager` | 池上限 160，超限回收最旧 |

持续型的核心是去重续期而不是重建（`EntityEffectManager.attach`）：

```ts
const key = command.entityId + "_" + command.effectKey;
const existing = this.activeEffects[key];
if (existing) {
    if (existing.node && cc.isValid(existing.node)) existing.node.setPosition(view.getEntityEffectLocalPosition(command.effectKey));
    if (existing.tween) existing.tween.stop();
    existing.tween = this.scheduleRecycle(key, command.duration);
    return;
}
```

同一实体重复请求只重置定时，回收由 `duration` 到期触发——`a5ce4caf` 的挪序修好后，`clearDynamic` 里特效永远先于它挂靠的实体消失。拖尾回收是另一条约束（`9643a8ad`，10 月才加）：停止发射后残粒还在飞，立刻回收会凭空断掉，所以等 `life + lifeVar` 秒：

```ts
private stopBulletTrail(bulletId: number): void {
    const particle = this.bulletTrailViews[bulletId];
    if (!particle) return;
    particle.stopSystem();
    this.bulletTrailStopDelays[bulletId] = particle.life + particle.lifeVar;
}
```

碎片飞溅 9 月出生（`253a1db3`）就带着 `maxActiveCount = 160` 的上限——成片死亡时先保帧率。这些约束都被边界保护着：10 月把命中特效从目标中心改到弹道与碰撞盒的交点（`b7b49df9`，`BulletLogic.ts` 84 行），改的只是命令参数——扫掠碰撞的交点位置随命令传过去，Logic 里没有一个 `instantiate`。

## 三、成熟方案也是这两句话

《Game Programming Patterns》把这两个机制各写了一章。Command 一章讲命令队列：**"By sticking that queue in the middle, we've decoupled the producer on one end from the consumer on the other."**——Logic 是生产者，渲染帧是消费者，中间的队列就是这份 `RenderCommand[]`。Object Pool 一章开头第一句：**"Improve performance and memory use by reusing objects from a fixed pool instead of allocating and freeing them individually."**——四个 Manager 共用的 `ViewPool`（键即约定：`"Effect_" + prefabPath`）是它的直接实现。这两处引擎文档不会替你写，只能在项目里撞一次记一次。

## 心得

特效系统的坑从来不在「怎么播」，在「怎么收」和「谁先收」。把表现收拢成命令之后，Logic 永远不用知道特效怎么回收；回收顺序是挂靠关系的镜像。边界立好之后，表现需求的演进落在命令参数里，逻辑层不动。

## 参考

- [Command — Game Programming Patterns](https://gameprogrammingpatterns.com/command.html)："we've decoupled the producer on one end from the consumer on the other"
- [Object Pool — Game Programming Patterns](https://gameprogrammingpatterns.com/object-pool.html)："reusing objects from a fixed pool instead of allocating and freeing them individually"
