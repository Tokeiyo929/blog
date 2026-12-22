---
title: 微信小游戏引力归因的三个坑
category: 代码解析
date: 2026-12-22
project: 地球防卫队
---

《地球防卫队》11 月底接入腾讯引力归因 SDK，上线后归因数据和事件对不上。12 月连修三个坑：事件漏报、归因参数丢失、跨项目凭据混用，`a5ce2c1b`（12-15）一笔收口。三个坑的共同点是静默——SDK 不报错，只是少记、记空、记到别的游戏头上。

## 一、事件漏报：身份没就绪时，事件去哪了

初接入 `bdc099d1`（11-25）的 82 行 GravityRuntime 只有一个队列，兜 `initializing` 期的广告事件；openid 未就绪、初始化失败、身份切换三种情况直接 `this.queue=[]`：事件没走任何出口，安静消失。openid 靠异步云登录下发，而这期间玩家已经在点广告了。

引力文档把 openid 的分量写得极重：「如产品为小游戏，则必须填用户openid（注意，不是小游戏的APPID！！！）」，腾讯回传页还有一句：「请确保传入真实有效的 openid ，否则会影响腾讯广告的归因判定，非常重要！」。身份漂移不是小事，事件不该陪着静默。`a5ce2c1b` 把规则写成两行注释：

```ts
// Only pre-login events may wait for the first valid identity. Never carry
// an authenticated session's events across an identity loss or change.
```

未登录期的事件可以等首个有效身份；已登录会话一旦身份丢失或变更，事件一律记 dropped，不许跨会话携带。配套的 GravityEventLog 只回执白名单字段（`$AdShow`、`$LevelPass` 这类业务名），token、openid、launch query 永不出现在 Console。这套桥接当周就考过一次试：`85887d73` 把 `reportWechatGravity*` 接进 RumbleGame 后，测试沙箱缺这批绑定，118 个断言连锁失败，`e1e716b8` 补 16 个 no-op 桩才恢复全绿。事件链路从游戏逻辑到 SDK，每一环都得在测试里存在。

## 二、归因参数丢失：SDK 只读一次 query，还缓存五分钟

广告位的归因参数（`click_id`、`gdt_vid` 等 7 个字段）时有时无。读 vendor 源码找到根因，`a5ce2c1b` 的注释写得直白：SDK 6.0.20 reads getLaunchOptionsSync only and prefers a five-minute query cache，即只读冷启动那一次，转发、分享拉回这些 enter 场景的参数全被五分钟缓存拦下。官方 6.0.20 release 的说明只有一句「数据上报策略优化」，时序行为文档没写，得自己撞。

修复是双源捕获加临时覆写，launch 和 enter 各取一次，凑齐 7 个字段：

```ts
const clickFields=['click_id','clickid','gdt_vid','weixinadinfo','ad_params','qz_gdt','gdt_traceid'];
for(const source of ['launch','enter'] as const){
    const options=source==='launch'?api?.getLaunchOptionsSync?.():api?.getEnterOptionsSync?.();
    const values=typeof options?.query==='string'?JSON.parse(options.query):options?.query;
```

随后把 SDK 内部的 `getQueryForGravity` 临时换成「优先用当前 entry」，initialize 返回后还原原方法。官方同步归因 FAQ 证明这本来就是一场时序赛跑：「用户点击广告的瞬间小游戏就被拉起并触发归因，但腾讯侧的点击检测可能存在几秒延迟」。我们的缓存又把发令枪往后推了五分钟，只能自己拆。

## 三、跨项目凭据混用：code 0 不等于归对了因

CI 同一仓库并存两个渠道 profile，token 最初从项目根的 `local/gravity-wechat.json` 读——所有 profile 共用一个文件，构建另一个渠道时拿到的还是这个项目的 token。而引力按 AccessToken 路由，`a5ce2c1b` 在 CI 脚本里补了一行注释：A valid token for a different game also returns code 0。另一款游戏的合法 token 也返回成功，事件流水号都在，只是全记到了错误的应用名下。

`0669aa88`、`f4a433dc`（12-11）两笔让 token 跟着 ProfileBundle 走、随配置分发；第二笔顺手把明文提交进了 git，与官方文档『请妥善保存避免泄露』背道而驰。`a5ce2c1b` 的收口是声明与值分离：profile 只存摘要，构建期比对：

```powershell
$bytes = [Text.Encoding]::UTF8.GetBytes("$($gravity.gravityAppId):$($gravity.accessToken)")
$digest = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant()
if ($digest -cne $gravity.appTokenSha256) {
    throw "Gravity token mismatch for $($Config.platform) application $($gravity.gravityAppId)."
}
```

摘要进 git、token 走 ProfileBundle 或环境变量，混用从静默成功变成构建失败。

三个坑收完，守门位置各不相同：漏报靠状态机把丢弃变成显式状态，参数靠 launch/enter 双源捕获，凭据靠构建期摘要校验。引力文档自己也在这条路上——把『！！！』和『请谨慎开启』写进参数表，用文字对抗同样的静默。

## 参考

- [微信小游戏快速集成（引力引擎）](https://help.gravity-engine.com/docs/client-sdk/cocos-creator/quickstart)
- [腾讯广告回传集成（引力引擎）](https://help.gravity-engine.com/docs/client-sdk/mini-games/advanced/tencent-ads-integration)
- [同步归因（引力引擎）](https://help.gravity-engine.com/docs/attribution/synchronous-attribution)
- [GravityEngine-Mini-Demo Release 6.0.20（GitHub）](https://github.com/GravityInfinite/GravityEngine-Mini-Demo/releases/tag/6.0.20)
