---
title: 微信小游戏 iOS 高性能+与 60 帧的构建开关
category: 代码解析
date: 2026-12-22
project: 地球防卫队
---

《地球防卫队》iOS 端有两个性能开关不归游戏代码管：渲染模式（高性能+）写在构建产物 game.json 里，帧率（60）靠运行时 API 显式请求。两件事的共同点是默认值靠不住——高性能+缺了前置条件会静默失效，60 帧"默认"着、引擎却从没向微信开口要过。12-17 两笔提交 `612b8715`、`d2276caf` 把它们钉进了 CI。

## 一、高性能+必须站在高性能模式之上

wechatgame 产物的 game.json 里，`iOSHighPerformance` 和 `iOSHighPerformance+` 是一对：后者站在前者肩膀上。官方文档把依赖写成明文：「高性能+模式是 高性能模式 的特性升级，要开通高性能+模式请先保证游戏已经在 高性能模式 下」。只写一枚 `+`，构建照样成功、游戏照样能跑——静默降级，没人报错。

所以 game.json 注入脚本把依赖做成了前置校验：

```powershell
if ($property.Value.'iOSHighPerformance+' -eq $true -and $property.Value.iOSHighPerformance -ne $true) {
    throw 'gameJson.iOSHighPerformance+ requires iOSHighPerformance=true.'
}
```

非 boolean 同样抛错，注入后回读校验每个旗标。测试配了对称断言：非法输入触发 Assert-Throws 后，game.json 的 hash 与注入前一致——失败的构建不许碰产物。

独立回退是另一半：只关 `+` 时 game.json 仍写 `iOSHighPerformance+: false`，不用动高性能模式本身。这不是过度设计，官方本来就按版本降级：「微信版本须 >= 8.0.45，低版本的微信会降级为高性能模式。」运行时会退回，构建配置也得让这条退路能独立操作。

## 二、引擎默认 60 帧，却从没向微信开口要过

`wx.setPreferredFramesPerSecond` 的文档写明：「可以修改渲染帧率。默认渲染帧率为 60 帧每秒。」默认 60 是微信运行时的意图，但得有人替游戏说出口。看 cocos-engine v3.8.8 的 pacer 源码（节选）：

```ts
private _targetFrameRate = 60;

set targetFrameRate (val: number) {
    if (this._targetFrameRate !== val) {           // 60 设 60，直接短路
        this._targetFrameRate = val;
        minigame.setPreferredFramesPerSecond(this._targetFrameRate);
    }
    // 省略：isPlaying 时 stop/start 重启循环
}
```

引擎启动时 initPacer 取配置（缺省 60）赋给 game.frameRate，再传导到 pacer——而 pacer 自己的初始值同为 60，`!==` 短路返回，平台调用一次都不会发生。整个生命周期里游戏从未向微信请求过帧率，全靠运行时自觉；省电模式下它给多少就是多少。

`d2276caf` 的修复是在构建期给 application.js 补上这句迟到的请求。Cocos 模板的唯一锚点是入口末尾的 `return cc.game.run();`，在它前面插一行：

```js
if (typeof wx.setPreferredFramesPerSecond === 'function') wx.setPreferredFramesPerSecond(60);
```

typeof 防旧运行时没有这个 API；幂等（已有前缀就跳过）防重复构建；锚点必须恰好一个，否则拒绝注入。CI 脚本注释把分寸写得很清楚："Request it once before the first tick. Eco mode still owns later changes."——只请求一次，之后的帧率变化仍归省电模式管，游戏不跟系统抢方向盘。

## 三、平台方也不指望默认值

Unity 团结引擎转小游戏的官方 SDK 把同样的思路写进模板：Runtime/wechat-default/game.json 里 `"iOSHighPerformance": true` 写死，`"iOSHighPerformance+": $ENABLE_IOSPERFORMANCEPLUS` 留成构建期开关——同两个旗标、同一份文件，同样选择在构建时决定。微信自家的 minigame-demo 也在 game.json 里显式带着 `iOSHighPerformance`。引擎商和平台方都不指望默认值，我们的 CI 只是补齐了同一课。

守门清单最后过一遍：profile 缺 `+` 报错；非法类型不动产物（hash 对照）；`+` 独立可关；锚点恰好一个；重复执行不重复插帧率请求。性能开关这类东西不报错，只在某台真机上表现为"怎么不太跟手"——把它们变成构建时能校验、能回退、能断言的普通代码，才算守住。

## 参考

- [wx.setPreferredFramesPerSecond（微信开放文档）](https://developers.weixin.qq.com/minigame/dev/api/render/frame/wx.setPreferredFramesPerSecond.html)
- [高性能+模式（微信开放文档）](https://developers.weixin.qq.com/minigame/dev/guide/performance/perf-high-performance-plus.html)
- [高性能模式（微信开放文档）](https://developers.weixin.qq.com/minigame/dev/guide/performance/perf-high-performance.html)
- [cocos-engine pacer-minigame.ts（GitHub，v3.8.8）](https://github.com/cocos/cocos-engine/blob/v3.8.8/pal/pacer/pacer-minigame.ts)
