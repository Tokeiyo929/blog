---
title: SpinePlayer 动画播放器封装
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 9-24 落地自研 SpinePlayer（`f109b5d0`），四天后激光武器接上 sliced 播放。封装边界一条：业务代码 `play("语义名")`，不接触 trackIndex 和原始动画名。

## 一、动作名是接口，track 是实现细节

直接用 `sp.Skeleton` 时，调用方要自己回答三个问题：放哪个 track、动画原始名叫什么、起手和循环两段怎么接。这些问题散在每个调用点里，每个实体自己拼 `setAnimation(0, "attack_01_new", false)`，同一套英雄动画在不同调用点写法各异。

`f109b5d0` 把回答收进配置：config 是 track 数组，外层下标即 trackIndex，内层是语义名到原始动画的映射。英雄实体的配置只有一条 track，`attack` 一个语义名背后挂着 sliced 区间参数：

```ts
function createHeroEmitterConfig(attackOptions = {}): SpinePlayerConfig {
    return [
        {
            idle: { animation: "standby", loop: true },
            move: { animation: "run", loop: true },
            attack: { animation: "attack", loop: false, ...attackOptions },
            die: { animation: "die", loop: false },
        },
    ];
}
// Hero_05: createHeroEmitterConfig({ sliced: [0.1667, 0.4], time: 0.67 })
```

同一个提交里 skill 文档一起进仓，文档与代码同一交付，用时不必翻别处。9-26 `db42ed38` 把敌我实体全部切到 `SpinePlayerAnimation`，它保持 `BaseAnimation.play(name, options)` 的兼容面，上层调用方一行没改。

## 二、倒放和分段，官方留白自己补

Spine 官方运行时指南写明 AnimationState 「can handle most animation playback needs, **except for playing backward**」——倒放是官方承认的空白。Web Animations API 的 `Animation.reverse()` 是标准件，Spine runtime 没有对应物，只能自己驱动 trackTime 逐帧回退（`_reverseTracks` 注册表 + `updateReverseTrack`），播放器外面看不出这是手写的。

`53924eeb` 补上分段播放和事件：clip 截取一段单次播放、tiled 把片段平铺填满指定时长、sliced 拉伸区间到目标时长。激光武器就是此用法（9-28 `b5814336`）：attack 动画中段才是真正的发射帧，前后都是预备和收势，`sliced: [0.1667, 0.4]` 加 `time: 0.67` 把发射帧区间拉成 0.67 秒，不必让美术改动画。战车行驶同理，`moveSliced: { animation: "move", sliced: [0.2, 0.5], time: 2 }` 取跑步中段循环成匀速行驶。链式调用也在这一批落地：`play("move").delay(2).play("attack")`。

## 三、Spine 官方指南、Web Animations API 与 TrackEntry

三处背书。Spine 官方 Applying Animations 指南写明倒放空白是官方认账的设计边界，不是我们用错了；MDN 对 `Animation.reverse()` 的定义是「立即反转播放方向」，Web 平台把倒放当常规能力；Spine API 参考里 TrackEntry 的 `timeScale` 支持负值——逐帧回退的底层通道官方留了，只是没做成 `reverse()` 那样的一步接口。

## 心得

封装的核心价值在配置表那层「语义名 → 原始动画 + 参数」的映射，播放器类只是执行它。激光需要截取发射帧时，四天就接上了，因为接的只是配置里多一个 sliced 参数，播放器一行没改；如果当初把动画名和 track 写死在调用点，这个需求就是全仓搜索替换。

## 参考

- Spine 官方运行时指南 Applying Animations：AnimationState 播放能力与倒放空白
- MDN `Animation.reverse()`：Web Animations API 的倒放标准件
- Spine API 参考：TrackEntry.timeScale 与多 track 播放模型
