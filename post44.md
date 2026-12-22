---
title: 循环音效的生命周期管理
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 10-21 一天里连发三笔音频提交，之后到 11-18 还在补音量滑条。循环音效是那种每个环节都简单、合起来最容易做烂的子系统：谁负责停、暂停要不要跟着战斗走、退出清不清，各有各的坑。

## 一、循环音效不能绑死在发起者身上

第一版循环音效是给子弹设计的：`StartBulletSound/StopBulletSound`，命令绑定 bulletId，子弹存在就响、消失就停。10-21 的 `e4a4b16a` 把它改成通用的 `StartSoundLoop/StopSoundLoop`，键从 bulletId 换成任意 `loopKey`。循环声不止子弹一种，第二天战车行驶就用上了 `car_drive`；而绑死发起者的停法挡不住异步加载和停止的竞态。

`playEffect` 之前要先异步加载音频片段，这段时间足够一次停止到达。先停后到的播放会把孤儿循环留在场上，退出战斗都停不掉。守卫是每个 key 一个请求计数：

```ts
private static _battleLoopRequests: { [key: string]: number } = {};

public static async playBattleSfxLoop(name: string, loopKey: string): Promise<void> {
    this.stopBattleSfxLoop(loopKey);
    const request = (this._battleLoopRequests[loopKey] || 0) + 1;
    this._battleLoopRequests[loopKey] = request;
    const audioClip = await this.loadAudioChip(name);
    if (!audioClip || !this._isSfxOn || this._battleLoopRequests[loopKey] !== request) return;
    this._playingBattleLoopSfx[loopKey] = cc.audioEngine.playEffect(audioClip, true);
}

public static stopBattleSfxLoop(loopKey: string): void {
    this._battleLoopRequests[loopKey] = (this._battleLoopRequests[loopKey] || 0) + 1;
    const audioId = this._playingBattleLoopSfx[loopKey];
    if (audioId !== undefined) cc.audioEngine.stopEffect(audioId);
    delete this._playingBattleLoopSfx[loopKey];
}
```

播放和停止都把计数加一；加载完成后核对计数，不等就把这次播放整个丢弃。停不需要知道音频加载到哪一步，它只宣布这个 key 的第 N 轮作废。

## 二、暂停跟随战斗，退出清干净

循环声管好了，还有两处生命周期要跟系统对齐。设置面板打开时战斗暂停（`pauseCombat(CombatPauseReason.Settings)`），但音频引擎不知道这件事，机关枪在暂停的战场上继续响。`e4a4b16a` 把 `SoundHelper.pauseAllSfx()/resumeAllSfx()` 挂进暂停和恢复路径，恢复时循环音效跟着战斗一起回来。

退出战斗的清理在第二天（`7fd7bb5c`）升级成 `stopAllSfx()`：`stopAllEffects()` 兜住所有散音效，再清循环注册表和一次性音效的记录表。局内局外各一首 BGM，进场 `InGameBgm`、回城 `Bgm`；播之前用 `isMusicPlaying()` 挡一手，音乐还在响就不重启，避免每次进出战斗都从头来一遍主城旋律。退出流程本身加了 `isExitingGame` 标志防重入，11-18 的音量滑条（`207545e6`）则把音量落进 SettingModel 持久化，静音开关联动 `setEffectsVolume`——音效开关从「不再发起播放」升级成「运行中的也调零」。

## 三、AbortController 的同一套思路

竞态守卫在 Web 平台有现成的标准件。MDN 对 `AbortController` 的定义是「a controller object that allows you to abort one or more Web requests as and when desired」，`abort()` 能在异步操作完成前把它作废。我们给每个 loopKey 维护的请求计数，是引擎没提供 abort 时的手写等价物，并不真的掐断加载，只是让过期请求的结果没人认领。

暂停、停止、音量这些入口，`cc.audioEngine` 的 API 文档本身就分好了类：`pauseAllEffects/stopAllEffects` 是两回事（暂停可恢复，停止不可恢复），`setEffectsVolume(0)` 静音运行中的实例。我们的问题大多出在把这两个动作混用：该暂停的清掉了，该清掉的挂起了。退出用 stop、设置面板用 pause，语义对齐之后 bug 没再回来。

## 心得

循环音效的正确姿势是一张注册表：key 唯一，开始和结束都走同一个入口，暂停跟随战斗，退出统一清理。散落在调用方的 `stopEffect(audioId)` 留一个就多一个孤儿循环，音频引擎只认 audioId，谁存了它谁负责在所有路径上停掉。

## 参考

- [AbortController - MDN](https://developer.mozilla.org/en-US/docs/Web/API/AbortController)：在异步操作完成前将其作废的标准接口
- [audioEngine - Cocos Creator 2.4 API](https://docs.cocos.com/creator/2.4/api/en/classes/audioEngine.html)：pauseAllEffects 与 stopAllEffects 的语义区分
