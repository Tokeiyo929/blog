---
title: 微信订阅消息按需续订实现
category: "[代码解析]"
date: 2026-12-16
project: 地球防卫队
---

《地球防卫队》微信端要推两类提醒：存钱罐满额、离线收益到账。12-15 到 12-16 的十一个提交加一次线上服务更新，把订阅从「存下来的开关」改成「意愿长存、额度按次补」：领奖那次点击顺手续订，拒绝过的不再打扰。WechatSubscription.ts 从 92 行涨到 234 行。

## 一、订阅被当成了开关

初版（12-08 `f152e3ef`）一天走通了整条链路：`requestSubscribeMessage` 弹窗拿授权，grant（序号 + 接受的模板）POST 到云存档后端的 `/client/wechat-reminders`，后端按存钱罐满额时刻下发。当时把订阅状态当开关建模：接受一次就持久化 pending，界面状态词写「已开启」；服务端每项只存一个布尔，每次授权把额度写成 1。当时看着没毛病——链路先跑通，「设置一次、长期有效」也是大多数人对订阅消息的直觉。

12-15 入口上线当天连出两件事。主界面入口点了没反应：弹层检查把永不关闭的新手引导 overlay 当成模态弹窗，`3469529d` 当天修复；状态查询失败时 `missingForInvite` 返回 null，同样无声无息，同笔提交改成渲染「查询中/待确认」的中间态。接着在微信开发者工具里又复现了一个：服务端两项都有授权，微信的「接收通知」主开关却是关的，游戏照样显示已开启。此前状态只读了服务端，微信本地设置根本没进判定，`d17b4df2` 才把 `getSetting({withSubscriptions:true})` 接进状态机。

而语义错位最深：微信的一次性订阅每 accept 一条只够发一条消息，玩家收到提醒回到游戏时授权已经花完，界面还挂着「已开启」。下一次满额没人再弹订阅窗，提醒就此断流。中间的补丁（`cc504fd9` 领奖后邀请、`d17b4df2` 统一入口并明示「每项仅提醒一次」）都是往开关模型上打腻子，模型本身没动。

## 二、意愿归意愿，额度归额度

12-16 上午先断了长期订阅的念想：公众平台后台（AppID 尾号 cbb60d）两条生效模板都是一次性订阅；官方文档明确小游戏长期订阅只支持「游戏更新提醒」，好友互动提醒、排行榜超越、流失召回都不接单个玩家的业务进度。SLG 里那种六个业务开关的订阅页，是把游戏偏好和微信授权分开存的 UI，不是拿到了长期订阅——我们找同名「消息通知」模板时，公共模板库的提示是「由于该模板被滥用过多，已不能选用」。

终版把两件事拆开：**玩家的意愿**（两类提醒各一个偏好，存服务端，关闭只停推送、不清额度）和**微信的授权额度**（按次累积、发送扣减、重复登记不叠加）。客户端续订嵌进领奖手势：点「领取」先跑预检，按微信记下的选择走三条路。

```ts
// WechatSubscription.ts planRenewal：预检只回答「这次点击能不能用」，自己绝不调起授权
const [ok,settings]=await Promise.all([this.sync(commerce),this.settings()]);
if(!ok||!settings?.mainSwitch||account!==this.account()||!this.canRenew(topic))return null;
const id=this.templates[topic],item=settings.itemSettings?.[id]??settings[id];
if(consent(item))return 'renew';        // 微信记住了同意 → 本次点击直接续订
return item===undefined?'invite':null;  // 没记住选择走邀请（每日至多一次）；拒绝过不再打扰
```

微信记住选择和拿到新额度是两件事——itemSettings 里的 accept 只说明「记住了同意」，不等于还有可发的次数，余量判断落在服务端额度上（`canRenew`：无 pending、状态为 false、未被 declined 拦截）。预检是异步的，可能晚于点击返回，而授权弹窗必须在点击手势内调用，所以规矩是：预检赶在点击生命周期内完成才能直接续订；晚到只能另起一次邀请弹窗，最多等 60 秒界面就绪，绝不替玩家扣扳机。

```ts
finish:()=>{
    if(!current())return;
    // Only a completed preflight can reuse this click. A late result needs a new tap.
    if(remembered){
        if(reminders.canRenew(topic))void reminders.renew(shop,topic);
        return;
    }
    const revision=panel.presentationRevision;
    void plan.then(action=>{
        if(!action||!current()||!panel.isValid||panel.presentationRevision>revision+1||
            (panel.node.activeInHierarchy&&!panel.isClosing)||!reminders.canRenew(topic))return;
        const main=this.panels.get(this.pageMain);
        if(main)void this.openWechatSubscription(main,topic);
    });
}
```

服务端（`local/backend-access/cloud-save-reminders`，仓库忽略目录）同日升级：额度累积、原子扣减、重复登记保护，MySQL 8.0.45 隔离库跑通两轮完整发送，并发不重复扣减，用户拒收（43101）走发送失败校正；部署时原有 49 条记录全部保留。客户端 116 项提醒相关测试通过，wechat-subscription.cjs 从 104 行涨到 525 行，其中一条测试名就是规范原文：**reward preflight never authorizes on its own, after a late reply, or across accounts**。

## 三、成熟开源项目走的是同一条路

参考项目都点名到文件。状态显示学微信官方小游戏示例 minigame-demo（`requestSubscribeMessage/index.js`）：按模板逐个读 consent 和拒绝，不合并成一个总开关；EastWorld/wechat-app-mall（`pages/goods-details/index.js`，22k stars）只在用户接受后才登记多模板并给反馈；sysucats/中大猫谱（`pages/manage/checkComment/checkComment.js`）把「记住了拒绝」和「一次性用完待续订」分开处理。服务端额度管理学 BodyOS（玩家完成日常操作时补授权）、piggmi（通知开关与可发送次数分开、授权累积、发送失败校正）、FISH（服务端管理剩余次数防重复发送）。这些项目缺的都是「按次」，我们初版也一样。

## 心得

微信小游戏拿不到业务进度类提醒的长期订阅，那就客户端把意愿存久一点，服务端把额度数清楚，补额度的时机挑在领奖那次点击上。意愿不等于额度，记住选择不等于还能发一条。这两对区分没做之前，界面上的「已开启」都是欠着的债。

## 参考

- [wx.requestSubscribeMessage（微信开放文档）](https://developers.weixin.qq.com/miniprogram/dev/api/open-api/subscribe-message/wx.requestSubscribeMessage.html)：手势限制原句、20004、「总是保持以上选择」与订阅状态值
- [小游戏订阅消息（微信小游戏开发指南）](https://developers.weixin.qq.com/minigame/dev/guide/open-ability/subscribe-message.html)：长期订阅仅支持游戏更新提醒
- [minigame-demo（微信官方示例）](https://github.com/wechat-miniprogram/minigame-demo)：requestSubscribeMessage 逐模板处理 consent 与拒绝
- [wechat-app-mall](https://github.com/EastWorld/wechat-app-mall)：用户接受后才登记多模板并反馈
- [中大猫谱](https://github.com/sysucats/zhongdamaopu)：区分记住了拒绝与一次性额度待续订
- [BodyOS](https://github.com/GGwujun/BodyOS) / [piggmi](https://github.com/dyz13514/piggmi) / [FISH](https://github.com/zzstar101/FISH)：日常操作补授权 / 额度累积与失败校正 / 服务端剩余次数防重复发送
