---
title: 命中特效与跳字的统一挂点
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 10-13 起连修一周表现层挂点：瞄准点、命中特效、伤害跳字，最后全部归到「攻击者一侧的碰撞盒交点」上。这些表现层精度问题的根源相同，挂点是随手取的，不是推导出来的。

## 一、同一次打击，两个视觉焦点

第一版命中特效挂在区域接触点上（`hitRegionContacts` 的 `contact.hitPosition`），跳字另取位置。同一次打击，火花在盒边任意处炸开、数字从另一处冒出。10-13 `3075e497` 把两者并成同一个 `damageFeedbackPosition`：

```ts
const targetCenterX = target.position.x + target.hitBoxOffsetX;
const side = attacker.position.x <= targetCenterX ? -1 : 1;
// 攻击者一侧的碰撞盒边中点：x = 中心 ± halfW，y = hitBoxOffsetY
```

横向战车游戏里攻击者基本都在目标左右，「左侧中心」让特效和跳字贴着受击面出现。同批提交（`7defa421`）还把瞄准点并进这套挂点体系：`getTargetAimPosition` 增加 `sourcePosition` 参数，Ground/Body 挂点带 `hitBoxOffset`，子弹落点不再只看目标自身坐标。但「左侧中心」只认水平方向：抛物线从天而降、扫掠从身后扫过时，左边中点仍然是错的。

## 二、中点升级成交点，来向显式传递

10-19 `b7b49df9` 把边中点升级为射线-盒交点：

```ts
public getHitFeedbackPosition(sourcePosition: Vec2, out: Vec2): Vec2 {
    const dx = sourcePosition.x - centerX;
    const dy = sourcePosition.y - centerY;
    if (MathUtil.abs(dx) <= halfWidth && MathUtil.abs(dy) <= halfHeight) return out.set(centerX, centerY);
    const scale = 1 / MathUtil.max(MathUtil.abs(dx) / halfWidth, MathUtil.abs(dy) / halfHeight);
    return out.set(centerX + dx * scale, centerY + dy * scale);
}
```

从攻击者连到盒中心，按两轴归一化比中较大的那个缩放出边界：水平来就交在侧面，斜着来就交在角上，已经在盒内就退回中心。同一周逻辑层配套改了两处。一是 feedback 事件统一用 `context.nextAttackId()` 编号，跨多段伤害的爆炸不再重复播特效；二是扫掠和爆炸显式传 `feedbackOrigin`，扫掠命中按上一帧位置 `from` 推算交点，而不是子弹已经飞过的当前位置——交点依赖来向，来向不能由「子弹现在在哪」隐式决定。中间几天（10-15、10-16）实体子弹和火焰机枪各自先修了一轮：接触点逐个播特效改成按 `getHitFeedbackPosition(source.position)` 取点，重复接触去重。

## 三、Unity 的 Raycast 和图形学的 Slab method

「攻击者到受击盒的交点」在成熟引擎里就是一次 raycast。Unity 的 `Physics2D.Raycast` 文档写明它的用途是「determining lines of sight, targets hit by gunfire」，返回的 `RaycastHit2D` 带 `point`（命中点）；文档还专门提醒射线起点就在碰撞体内的情况（fraction 为 0、法线取射线反向）——我们「盒内退回中心」处理的是同一类边界。

几何本身是图形学的老题。射线与轴对齐包围盒求交的标准解法叫 slab method（Wikipedia 有专门条目）：把每个轴的进出区间求出来，取最大的进入 t 和最小的离开 t，区间仍有重合就有交点。我们的 `1 / max(|dx|/halfW, |dy|/halfH)` 是它在「原点在盒外、只要近交点」时的退化形式，一行写完。

## 心得

挂点是推出来的，不是随手取的：特效和跳字都用 `getHitFeedbackPosition` 的同一个返回值，来向由调用方显式传入。所以修法不是挪参数，而是把交点算出来。

## 参考

- [Physics2D.Raycast - Unity 文档](https://docs.unity3d.com/ScriptReference/Physics2D.Raycast.html)：射线命中点与起点在碰撞体内的边界处理
- [Slab method - Wikipedia](https://en.wikipedia.org/wiki/Slab_method)：射线与 AABB 求交的标准算法
