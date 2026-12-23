---
title: Spine 倒放与分段播放的实现
category: sdk
date: 2026-12-23
project: 炮塔大作战
---

炮塔大作战 9-24 一天进了三个提交把 SpinePlayer 从 0 到 1：`f109b5d0` 建系统、`ce6ff907` 补动画衔接、`53924eeb` 补事件和动画分段；9-28 `db42ed38` 敌我全部改用，9-29 `77f835cb` 把 Sprite 序列帧替换掉。现在这份封装 2569 行，核心问题只有一个：官方运行时只有「setAnimation 一个循环布尔」，倒放、区间循环、凑时长这些需求没有落点。

## 一、美术的四类需求官方 API 接不住

官方组件的一层是 `setAnimation(trackIndex, name, loop)`，Cocos 引擎 3.8.8 的实现停在签名上（`cocos/spine/skeleton.ts:947`），循环只有布尔。美术要的四类需求它都接不住：受击回摆要倒放；起手帧到收手帧之间循环要区间；攻击动画要和固定冷却对齐，就得凑时长；move 和 back 是同一个 raw 动画的两个别名，切名不该重播。

排队也接不住。spine-runtimes 4.2 TS 运行时给 `setAnimationWith` 写的 doc 是「Sets the current animation for a track, discarding any queued animations」——每次调用清空队列，想串段必须自己搭队列。此前项目的动画靠 Sprite 序列帧撑着（`77f835cb` 到 9-29 才全量替换成 Spine），序列帧只有帧下标，没有轨道时间可言。

## 二、接管 trackTime

SpinePlayer 的做法是冻结运行时、自己推轨道时间。倒放在 `startReverse` 里把 `entry.timeScale` 置 0、loop 模式下 `trackEnd` 拉满（`SpinePlayer.ts:1755`），起点从 duration 往回走，运行时从此不动这个 entry；每帧在 update 里递减（`SpinePlayer.ts:622`）：

```ts
this.setTrackTime(state.entry, state.entry.trackTime - dt * state.timeScale * this.timeScale);
if (state.entry.trackTime > 0) { continue; }
```

到 0 时 loop 模式回卷到 duration，非 loop 模式发 complete 并续链。每条 track 有独立的 ReverseTrackState，多条同时倒放互不干扰。

区间循环走 `ClipTrackState{start,end,loop,reverse,timeScale}`，`updateClipTracks`（`SpinePlayer.ts:1236`）在 start 和 end 之间推时间，正向到 end 停、反向到 start 停，loop 时回卷另一端。起点任意、终点缺省为动画全长。

凑时长有两种算法，共用同一道算式：head + 中段填充 + tail，`bodyFill = time - head - tail`，time 是墙钟目标总时长。tiled（`SpinePlayer.ts:884`）把中段按原速循环——`floor(bodyFill/bodyDuration)` 个整段加一个余量半段（`SpinePlayer.ts:913`），全部用 `queueTrackAction` 串成队列；sliced（`SpinePlayer.ts:949`）把中段拉伸——`timeScale = base × bodyDuration / bodyFill`（`SpinePlayer.ts:971`），三段播完刚好对齐目标时长。`bodyFill` 算出来非正时两个入口都降级为整段播一次，不硬凑。两者都不支持 reverse，代码里 warn「将按正向播放」。

别名不重启有个硬条件：同一 raw 动画、非倒放、且新旧两边都配了 loop，才走 retarget 复用当前 TrackEntry（`SpinePlayer.ts:1671`），只清队列、重绑事件，`trackTime` 不动——move 和 back 来回切不重播就是这么来的。倒放被这条条件直接排除；clip 请求在 `playOnTrack` 入口处就不进 retarget 分支，两者都正常重建。

## 三、官方为什么不提供这些

spine-runtimes 的 doc 把边界划得很清楚。`AnimationState.update()` 的注释是「Increments each track entry trackTime()」——运行时只负责把轨道时间往前加；`TrackEntry.trackTime` 的注释是「The track time can be set to start the animation at a time other than 0, without affecting looping」——这个字段可写是官方设计；`TrackEntry.timeScale` 的注释是「Multiplier for the delta time...causing time for this animation to pass slower or faster」——拉伸只是乘法。

所以倒放和分段不是引擎缺失，是官方把轨道状态全部暴露成可写字段、把补全的位置留给了应用层。Cocos 官方组件停在 setAnimation 一层没有继续做，也印证这个判断。SpinePlayer 的 2569 行里真正属于「多出来的能力」的只有一件事：把负增量、区间裁剪和中段填充算式写进了 update 循环。

## 心得

「倒放」翻译成「trackTime 负增量」是整个封装的第一步；三段拆法把「凑时长」从美术口头约定的魔法数字变成可校验的算式，算不通就降级而不是硬凑。别名不重启的条件反过来看最有用：同 raw 动画不代表能复用 entry，loop 对齐了才能。

## 参考

- [spine-runtimes — GitHub](https://github.com/EsotericSoftware/spine-runtimes)
- [cocos-engine — GitHub](https://github.com/cocos/cocos-engine)
