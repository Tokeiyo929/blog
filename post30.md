---
title: 动态 import 不等于懒加载：回传 SDK 走构建期隔离
category: "[代码解析]"
date: 2026-12-14
project: 最强斗士
---

《最强斗士》接引力引擎数据回传：微信一次过，抖音照抄后真机启动即炸——Cocos Root bundle 急切执行依赖表里每个模块，`import()` 挡不住包内腾讯代码。终版平台变体加构建期剪依赖表，身份只认云存档登录响应。

## 一、微信先立身份门控，雷埋在动态导入里

11-25 首接（`bdc099d1`，20 个文件 +806 行）先写了 docs/gravity-wechat-integration.md（196 行）立规矩：openid 只认云存档登录响应，不从 accessToken 猜，也不复用已被消费的 wx.login code；SDK 用 `import()` 动态导入，`connectWechatGravity` 等 openid 到手才调。门控照官方文档抄：参数表里 openid 标着「string 是」，且要在 initialize 的 then 回调之后才能继续调事件上报。11-27（`931f3f72`）把腾讯 DN 的上报独立成 WechatTencentDn.ts 桥——官方文档写明包内集成的腾讯广告 SDK 会自动上报 REGISTER、RE_ACTIVE，START_APP 由腾讯侧自动采集，这条路径要留着但得自己控制。

雷这时已经埋下：所有人都把 `import()` 当成了懒加载保障。微信渠道没炸，是因为标准包里的腾讯 DN 代码在微信上本来就该跑。

## 二、抖音照抄，炸在启动期

12-07（`cf6552da`）接抖音，ByteDanceGravity.ts 52 行，照微信模式复制，SDK 仍是同一个标准包。理由很简单：同一家 SDK、同一份文档，微信能用，抖音没理由不能用。

真机启动即炸。机制是事后才读懂的——isolate.cjs 里后来补的那行注释：Cocos Root bundle 急切执行依赖表里每一个模块，哪怕这个模块只是被别处 `import()` 动态引用。动态导入的模块照样进 Root 依赖表、照样启动期执行，`import()` 给的只有「拿到导出的时机」，没有「执行延后」。标准包里的腾讯 DN 代码在抖音端启动即跑，平台不对，炸。

第二个坑跟着来：catch 里只打了 stage 字符串，真机远程两眼一抹黑，`f715e46c`、`64cea70b` 两轮往日志里补 openid 打印盲调。错误对象里本来就有数字错误码，一个字段的事。

## 三、修复的四刀：变体、剪依赖表、错误码、身份换源

12-08（`11c57c86`）先止血两刀。抖音用的 SDK 换成 no_dn 变体，腾讯实现是空壳，包里不再有腾讯 DN 代码；再写 isolate.cjs，构建期把 Root 依赖表里没用到的那个变体剪掉：

```javascript
// ci/common/tools/gravity-sdk/isolate.cjs（节选）
const standardEntry = './gravityengine.mg.cocoscreator.min.mjs_cjs=&original=.js';
const noDnEntry = './gravityengine.mg.cocoscreator_no_dn.min.mjs_cjs=&original=.js';
const unusedEntry = platform === 'bytedance' ? standardEntry : noDnEntry;
// Cocos eagerly executes every Root dependency, even SDKs imported lazily by another module.
```

正则匹配 Root 注册头的依赖数组与 setters，校验后把 unusedEntry 从两份列表里剪掉；注册头匹配不到、SDK 条目的 setter 不是 null，构建直接失败。注意剪的是**没用到的**变体：在用的那个必须留在依赖表里，它照样被 Root 急切执行，只是内容换成了平台正确的壳。12-09（`2676d9a6`）把 isolate 提升为 ci/common 公共步骤，两个渠道都过这道检查，构建日志留痕「ByteDance bundle Gravity SDK entry checked」，产物对得上：12-08 的抖音构建 Root 依赖表里只剩 no_dn，12-11 的微信构建里只剩 standard。

同一天（12-09 `7fac8ab4`）把桥重写。错误日志只暴露数字码：`const code=error?.errcode??error?.errNo??error?.code;`——微信和抖音的 API 本来就是 errcode 数字制，原始错误文本可能带凭据，不上远端。$AdShow 广告曝光在抖音渠道 SDK 钩子不触发，改成手动 track 外加 32 条业务缓冲，initialize 完成前先排队；同一次重写顺手删掉了 `sdk.getDouyinOpenId(code)`——它要拿客户端再发起的一次登录去换 openid，而云存档登录响应里本来就有。12-11（`b5efedc6`）收尾：签名改成 `connectByteDanceGravity(openid)`，桥里 loginTask/client.login 那 30 行登录逻辑整个删掉，openid 由调用方从云存档登录响应传进来，云端做 tt code2session，AppSecret 不出服务端。

## 四、为什么守得住

官方文档那句其实是明牌：「CocosCreator SDK 仅针对【微信小游戏】平台集成了腾讯广告小游戏SDK。对于CocosCreator项目发布至其他平台（如抖音小游戏、快手小游戏等），我们未集成任何媒体的SDK」。当时没把这句读成构建约束，读成了运行时说明。

同类事在成熟项目里有现成答案。Sentry 的 SDK Philosophy 原句：「We never want our SDKs to be the cause of customer breakage. …if our SDK runs on an outdated browser we must be resilient enough to gracefully fall back to silently not doing anything」——SDK 不能成为客户的故障源，平台不对就静默不干活。我们把它做成构建期不变量：每个平台的 Root 依赖表里，引力 SDK 只能出现一条，且必须是平台正确的那条。身份链也是老规矩：抖音官方把 code2session 挂在服务端管理的文档路径下，code 换 session 在服务端做；wechatpy 的 wxa.py 里 code_to_session 同样由开发者服务器拿 code 换 openid，secret 走请求参数。客户端拿 code 直接换身份的路径，从一开始就不该存在。

代价照旧要认：每次升级引力 SDK 要重跑 isolate 校验，gravity-vendor.cjs 的 4 个用例和 gravity-runtime.cjs 的 16 个用例守着；no_dn 变体是手工剥离的，升级时要做一遍差异确认。

## 参考

- [CocosCreator 快速集成（引力引擎）](https://help.gravity-engine.com/docs/client-sdk/cocos-creator/quickstart)——openid 必传、initialize 门控、腾讯 DN 仅微信集成的原句
- [SDK Philosophy（Sentry）](https://github.com/getsentry/develop/blob/master/src/docs/sdk/philosophy.mdx)——SDK 不得成为客户故障源的原句
- [code2session（抖音开放平台）](https://developer.open-douyin.com/docs/resource/zh-CN/mini-game/develop/api/server-management/login-management/code2session)——挂在服务端管理路径下的换身份接口
- [wechatpy wxa.py](https://github.com/wechatpy/wechatpy/blob/master/wechatpy/client/api/wxa.py)——code_to_session 在开发者服务器侧完成的参考实现
