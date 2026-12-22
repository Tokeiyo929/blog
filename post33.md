---
title: 微信订阅消息按需续订实现
category: 代码解析
date: 2026-12-22
project: 地球防卫队
---

《地球防卫队》微信端要推两类提醒：存钱罐满额、离线收益到账。12-08 到 12-17 的八个提交加一次线上服务更新，把订阅从「存下来的开关」改成「意愿长存、额度按次补」，又补上首次合并申请、超时护栏和网页模拟预览。WechatSubscription.ts 从 92 行涨到 263 行，专项测试 631 行 17 条。

## 一、订阅被当成开关

初版（12-08 `f152e3ef`）一天走通整条链路：`requestSubscribeMessage` 弹窗拿授权，grant（序号 + 接受的模板）POST 到云存档后端的 `/client/wechat-reminders`，后端按存钱罐满额时刻下发。当时把订阅状态当开关建模：接受一次就持久化 pending，界面写「已开启」；服务端每项只存一个布尔。「设置一次、长期有效」是大多数人对订阅消息的直觉，当时看着没毛病。

12-15 入口上线当天连出两件事：弹层把永不关闭的新手引导 overlay 当成模态弹窗，主界面入口点了没反应（`3469529d`）；服务端两项都授权、微信「接收通知」主开关却是关的，游戏照样显示已开启，`d17b4df2` 才把 `getSetting({withSubscriptions:true})` 接进状态机。语义错位更深：一次性订阅每 accept 一条只够发一条，玩家回到游戏时授权已花完，界面还挂着「已开启」，下次满额没人再弹窗，提醒断流。`cc504fd9` 领奖后邀请、`d17b4df2` 统一入口，都是往开关模型上打腻子。

按需续订上线（12-16 `53aa24b8`）后又冒出两层新问题。弹窗次数有限：领哪个奖励只续哪个模板，两项从没授权过的新玩家要被弹两次窗才能订全。原生订阅面板则是玩家手里的异步黑洞：玩家可以停在面板上九十秒、切后台再回来，回调到达时界面已经刷新过一轮，迟到的结果会 settle 一个过期请求；服务端同步一卡就挂住 UI；20004 这样的错误码直接漏给玩家，没人看得懂。

## 二、意愿归意愿，额度归额度

12-16 上午先断了长期订阅的念想：公众平台后台（AppID 尾号 cbb60d）两条生效模板都是一次性订阅；官方文档明确小游戏长期订阅只支持「游戏更新提醒」；找同名「消息通知」模板时，公共模板库的提示是「由于该模板被滥用过多，已不能选用」。终版把两件事拆开：**玩家的意愿**（两类提醒各一个偏好，存服务端，关闭只停推送、不清额度）和**微信的授权额度**（按次累积、发送扣减、重复登记不叠加）。

客户端续订嵌进领奖手势：点「领取」先跑预检，按微信记下的选择走三条路。

```ts
// WechatSubscription.ts planRenewal：预检只回答「这次点击能不能用」，自己绝不调起授权
const [ok,settings]=await Promise.all([this.sync(commerce),this.settings()]);
if(!ok||!settings?.mainSwitch||account!==this.account()||!this.canRenew(topic))return null;
const id=this.templates[topic],item=settings.itemSettings?.[id]??settings[id];
if(consent(item))return 'renew';        // 微信记住了同意 → 本次点击直接续订
return item===undefined?'invite':null;  // 没记住选择走邀请（每日至多一次）；拒绝过不再打扰
```

预检是异步的，可能晚于点击返回，而授权弹窗必须在点击手势内调用：预检赶在点击生命周期内完成才能直接续订，晚到只能另起邀请弹窗，绝不替玩家扣扳机。服务端同日升级额度累积、原子扣减、重复登记保护，MySQL 8.0.45 隔离库跑通两轮完整发送，用户拒收（43101）走发送失败校正。

当天傍晚的 `8241a584` 处理弹窗次数：微信记下的选择其实是三态——没答过、同意过、拒绝过。旧的 declined 存储把三态压成两态（`getStorageSync(key)===true`），首次邀请和后续续订混在同一条路径上。修复后只对「两项都没答过」的玩家一次申请两个模板，答过任何一个就走单项续订，拒绝过的照旧不打扰：

```ts
// statusForEntry：firstInvite 只在两项都「没答过」时成立
let firstInvite=!!renewal;
for(const topic of topics){
    const id=this.templates[topic],item=settings.itemSettings?.[id]??settings[id];
    if(firstInvite&&(item!==undefined||!this.canRenew(topic,true)))firstInvite=false;
}
if(firstInvite)display.inviteBoth=true;
```

12-17 的 `575ec82b` 补异步护栏：`withDeadline` 给原生面板 90 秒、服务端同步 15 秒，迟到的回调无法再 settle 一个过期请求；`failureText` 把错误码翻译成人话——20004 是「请开启微信通知权限后重试」，10002/10003 是「网络异常，请稍后重试」；反馈回调在服务层校验账户未切换、在 UI 层校验弹窗还活着，旧账户的授权结果漏不到新账户的界面上。

同一笔提交还动了门面：弹窗 UI 从六种状态词（查询中/已关闭/未开启/不可用/待确认/未订阅）压成两枚徽章加一个「开启提醒」按钮，两项都订上按钮就消失。另外加了 `createReminderPreview`：DEBUG 构建里用内存版微信 API 模拟全部订阅状态，query 参数 `pig`/`offline`/`notifications` 各取 `1`/`off`/`blocked`/`unavailable`，整个状态机在浏览器里就能点一遍，不用开微信开发者工具。

## 三、成熟开源项目走的是同一条路

参考项目都点名到文件。状态显示学微信官方小游戏示例 minigame-demo（`requestSubscribeMessage/index.js`）：按模板逐个读 consent 和拒绝，不合并成一个总开关；EastWorld/wechat-app-mall（`pages/goods-details/index.js`，22k stars）只在用户接受后才登记多模板并给反馈——首次合并申请与它同向，请求永远跟着用户手势走，只是把手势的性价比算得更足；sysucats/中大猫谱（`pages/manage/checkComment/checkComment.js`）把「记住了拒绝」和「一次性用完待续订」分开处理。服务端额度管理学 BodyOS（日常操作补授权）、piggmi（授权累积、发送失败校正）、FISH（服务端剩余次数防重复发送）。这些项目缺的都是「按次」，我们初版也一样；异步护栏和三态意愿记录不在开源样本里，是被原生面板的坑逼出来的。

## 心得

微信小游戏拿不到业务进度类提醒的长期订阅，那就客户端把意愿存久一点，服务端把额度数清楚，补额度的时机挑在领奖那次点击上。意愿不等于额度，记住选择也不代表额度还在——没答过、同意过、拒绝过是三态，不是两态。原生面板攥在玩家手里，超时、账户校验和一条不依赖真机的预览路径，是这套机制能活着跑下去的护栏。

## 参考

- [wx.requestSubscribeMessage（微信开放文档）](https://developers.weixin.qq.com/miniprogram/dev/api/open-api/subscribe-message/wx.requestSubscribeMessage.html)：手势限制原句、20004、「总是保持以上选择」与订阅状态值
- [小游戏订阅消息（微信小游戏开发指南）](https://developers.weixin.qq.com/minigame/dev/guide/open-ability/subscribe-message.html)：长期订阅仅支持游戏更新提醒
- [minigame-demo（微信官方示例）](https://github.com/wechat-miniprogram/minigame-demo)：requestSubscribeMessage 逐模板处理 consent 与拒绝
- [wechat-app-mall](https://github.com/EastWorld/wechat-app-mall)：用户接受后才登记多模板并反馈
- [中大猫谱](https://github.com/sysucats/zhongdamaopu)：区分记住了拒绝与一次性额度待续订
- [BodyOS](https://github.com/GGwujun/BodyOS) / [piggmi](https://github.com/dyz13514/piggmi) / [FISH](https://github.com/zzstar101/FISH)：日常操作补授权 / 额度累积与失败校正 / 服务端剩余次数防重复发送
