---
title: 分享奖励的存档合并
category: gameplay
date: 2026-12-16
project: 地球防卫队
---

《地球防卫队》每日分享领 50 钻石上线第二天就出问题：领完奖退出重进，钻石、领取记录、账号进度一起回退。12-11 一天连传五轮修复包，改动归并进 `b5efedc6`「分享这种玩家主动行为存档」。分享产生的状态要单独合并、即时上云。

## 一、问题和现象

用户前后报了四条表现：领奖后退出重进钻石没了还要重新分享；账号进度也回退；分享完回来按钮停在「分享给好友」；分享完没领奖就退出，重进还得再分享一次。微信开发者工具复现第一条：领奖后本地 150 钻石加一次升级，冷启动选了旧云档，余额退回 100，领取记录和升级一起消失（复现记录 `qa-save-repro-result.json`）。抖音旧包方向相反——本地档保得住，但启动日志显示它压根没接云存档，换台设备进度就没了。一共五个缺陷，根子都一样：分享领奖的状态被当成普通进度对待。

## 二、解决方案

第一版（12-10 `c3bcd877`「分享」）的判定分两端：抖音接 `tt.shareAppMessage` 的 success 回调；微信拿不到任何回执，只能推断——切到后台满 3 秒再回来算分享成功。当时看是唯一可行的路，回归测试 `tests/share-platform.cjs` 也从这版起步（62 行）。领奖流程本身没立即出问题，出问题的是它写下的状态怎么活过下一次选档。

选档逻辑原本按 rebirthCount、stage、level 逐字段高者胜。领奖只加钻石不升进度，字段全输，整份本地档被旧云档覆盖。第一轮修复（11:44 上传）给比较加了 `saveUpdatedUtc` 后写胜、同源打平保本地，并给抖音接上云存档，156 项回归通过。但用户实测依旧回退：另一台设备上传了一份**时间更新但不含本次领奖**的云档，选档赢了，领取记录照样被冲掉。第二轮（12:27）在选档之后补了一次字段级合并——`retainShareReward` 把另一份档里更新的 `claimedShareRewardDay` 合回来，领取日期就是幂等键，同日只补一次，158 项回归。

第三轮修「领完奖立刻清后台」。旧包领奖后的存档排进普通上传队列，而 `RumbleCloudSave.ts` 里 `CLOUD_SAVE_MIN_INTERVAL_MS=60000`——最坏要等 60 秒才上云，清后台时云端只有领奖前的数据。修复是给领奖单独开一个绕过节流的检查点：

```typescript
async checkpointShareReward():Promise<void> {
    // Finish an older write first so the share update uses its confirmed cloud revision.
    if(this.task)await this.task;
    const retrying=!!this.pending;
    if(await this.flush(true)&&retrying)await this.flush(true);
    if(this.pending)this.requestUpload('reward');
}
```

先等在途写入完成、拿到已确认的云端 revision，再立即提交，顺序不能反，否则领奖数据会盖在旧 revision 上被并发写乱。第四轮（13:00 上传，159 项回归）之后用户又报按钮不解锁：旧判定要求先收到 `onHide` 且后台停满 3 秒，分享后快速返回或宿主只发 `onShow` 就被拒。13:15 改成收到 `onShow` 即解锁，162 项回归。13:33 补上最后一条：分享成功但没领奖就退出，待领取标记只写了本地，要等下一次普通同步才上云——分享成功现在也走即时检查点，重进从云档直接领，163 项回归。12-15 的 `189ba8d0` 又堵了一个口子：切后台超过 120 秒的迟到 `onShow` 不能再触发奖励（分享激活的本次登录金币翻倍不能被挂机骗走），过期回调在 `shareToFriend` 里用 `Date.now()<expiresAt` 直接判负。

## 三、成熟参考方案

微信 2018-05-16 公告写明：新版本起开发者「无法获知用户是否分享完成」，背景是惩罚强制分享、分享后承诺利益的滥用，所以微信端只能推断，这是平台给的约束，不是我们的选择；抖音官方文档的 `tt.shareAppMessage` 明确提供 success/fail 回调，两端差异只能分别适配。云存档侧，Google Play 游戏服务的 `SnapshotsClient` 提供几档冲突政策：`RESOLUTION_POLICY_MOST_RECENTLY_MODIFIED` 的文档原话警告 "it is possible that a player's changes may get lost"，第一轮踩的就是它；`RESOLUTION_POLICY_HIGHEST_PROGRESS` 进度高者胜，和我们最初的 rebirthCount/stage/level 一样，同样保不住「领了奖但没升进度」的状态；对得上的是 `RESOLUTION_POLICY_MANUAL`——冲突交还应用自己解，文档说这样才能保证 "no user changes to the state of the save game will ever be lost"。`retainShareReward` 就是 MANUAL 的一次落地：整档选边之外，对领取记录做单独合并。

这套做法收尾就是一条规则：进度可以选边，奖励只能合并，玩家主动行为产生的写入不能搭普通同步的车。遗留三件事——手机体验版的清后台复测没跑完；受影响玩家的历史进度还没恢复；微信端的「分享成功」始终是推断，好友是否真收到无从确认。

## 参考

- [微信公众平台《分享功能调整说明》（知晓程序转载）](https://www.163.com/dy/article/DI5JK1HO0511J0N4.html)
- [抖音开放平台 tt.shareAppMessage 文档](https://developer.open-douyin.com/docs/resource/zh-CN/mini-game/develop/api/javascript-api/open-capacity/retweet/tt-share-app-message)
- [Google Play services SnapshotsClient 文档](https://developers.google.cn/android/reference/com/google/android/gms/games/SnapshotsClient)
