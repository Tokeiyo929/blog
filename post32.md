---
title: 抖音推荐流直玩接入
category: 代码解析
date: 2026-12-16
project: 地球防卫队
---

《地球防卫队》抖音端 12-15 一天接入推荐流直玩：获客卡从推荐流直进主界面，复访卡按存钱罐、离线收益的就绪时间召回老玩家，提交 `9c70401e` 新增 449 行。真机首测就撞上「不存在相关就绪数据」。

## 一、预加载把一次启动拆成了两段

直玩卡的机制是预加载：抖音把游戏进程提前拉起来，用户还没点卡。官方接入指南给出的数据是接入获客版后新增激活人数贡献 27.5%、新增激活收入贡献 16.8%——量大到不能糊弄。当时最省事的做法是不分启动来源照常启动，游戏本来就是这么启动的，直玩卡无非另一个入口。但预加载阶段进程已经活着，不区分的话预启动用户全被创角写档、计入活跃，官方风险提示原话警告这会造成「大量非真实用户的请求和资源占用」。而且一次直玩冷启动跨 Load 和 Main 两个场景，`onShow` 在用户点卡之前就触发。`assets/Shared/DouyinFeed.ts` 的类头注释把这条约束钉死了：

```typescript
// One cold launch spans the Load and Main scenes. onShow alone never means a card was clicked.
get preview():boolean{return !!this.launch&&!this.entered;}
get target():'main'|'pig'|'offline' {
    if(this.launch?.scene!==1)return 'main';
    return this.launch.contentID&&this.launch.contentID===this.content?.pig?'pig':'offline';
}
```

`preview` 表示进程活着但没人点卡，`target` 决定这次直玩启动最终落在哪个界面：获客卡（scene 0）进主界面，复访卡（scene 1）按文案 ID 对号进存钱罐或离线收益弹窗。

## 二、feedEnter 才算进入，就绪时间交给托管

终版把启动识别、只读预览和就绪上报拆成两个类。启动时 `getLaunchOptionsSync` 看 scene 后四位是不是 3041，再从 query 的 `feed_game_scene`、`feed_game_channel`、`feed_game_content_id` 算出 target。`preview` 期间整个游戏只读：不写存档、不初始化统计和云存档，`Load.ts` 里连 `startGameAnalytics` 都挂到了首次 feedEnter 之后；`reportScene 7001` 也压到目标界面就绪才报（官方规定不报 7001 卡片不展示，报早了等于拿预启动状态冒充可交互）。老版本抖音没有 `onFeedStatusChange`，按官方文档的建议降级监听首次触摸兜底。

复访侧先查订阅：`checkFeedSubscribeStatus` 返回 false 才展示订阅入口，`requestFeedSubscribe` 拉起面板。官方要求这个调用必须发生在 `onTouchEnd` 回调内，联调时第一次点订阅按钮没反应，定位到是新手引导层挡住了点击判断，换成 Cocos 原生按钮事件才保证同步触发。订阅成功后上报就绪时间：

```typescript
private store(contentID:string,due:number):void {
    if(!Number.isSafeInteger(due)||due<0)return;
    const rightValue=String(due);
    if(this.scheduled.get(contentID)===rightValue)return;
    this.scheduled.set(contentID,rightValue);
    const fail=(error:unknown)=>{
        if(this.scheduled.get(contentID)===rightValue)this.scheduled.delete(contentID);
        console.warn('[douyin-feed] store',contentID,error);
    };
    try {
        this.api.storeFeedData({scene:1,contentID,status:due?1:0,leftValue:'timeStampMs',operator:'>=',rightValue,fail});
    }catch(error){fail(error);}
}
```

离线收益的就绪时刻是最后存档时间加 28800 秒（8 小时上限）再叠遗物加成，存钱罐取存满时刻、当天领完了封到午夜；`rightValue` 没变就不重报，切后台时才调 `background()` 算账。后台侧开通了免服务端托管，平台按上报的时长自动召回，省掉自建查询接口的 QPS 评估，代价是托管只支持「按时长判断」，我们两个场景恰好都是时长型。三个场景的文案 ID 配进 `ci/profiles/ChenGuangJiHua/profile.json`：

```json
"feed": {
  "acquisition": "CONTENT17238062850",
  "offline": "CONTENT17553486338",
  "pig": "CONTENT17870443010"
}
```

真机首测扫的是离线收益的复访测试码，抖音直接回「不存在相关就绪数据」——就绪时间报在 8 小时之后，平台查的是当下，自然查不到，官方 FAQ 有这条。出联调包把两个场景改成 1 秒就绪（`rightValue` 等于当前时间加 1000 毫秒），传 1.0.5 测试通道重新生成测试码，离线收益和存钱罐真机都过了。撤联调代码出正式包时撤漏了一次，4 项云存档测试当场失败，撤干净后 79 项全过。

## 三、成熟方案走的是同一条路

Branch 的文档把这套机制叫 deferred deep linking，定义是「把没装 App 的用户在首次安装后立刻路由到具体内容」：链接数据穿透下载过程，首次启动时按参数路由。`feed_game_content_id` 干的是同一件事，只是发生在小游戏容器预加载里。复访的订阅激励，官方复访指南给的示范案例是百炼英雄：用游戏内道具引导玩家订阅提醒，就绪后卡片点开直达奖励界面——存钱罐和离线收益这两个场景与它同构。托管与自建的选择上，官方文档写明开发者服务器接入要自行评估能承载的查询 QPS、高峰期会有高并发就绪查询；托管免掉这一层，但只支持时长判断，约束对上了才选托管。

## 心得

联调时把 8 小时压成 1 秒，整条链路一次跑通，比在真实时间里等靠谱。就绪时间是报给平台的召回依据，报早了平台查不到可展示的奖励，报晚了就召不回人；预启动期间每写一条存档，统计里就多一个不存在的玩家。

## 参考

- [获客版-接入指南（抖音开放平台）](https://developer.open-douyin.com/docs/resource/zh-CN/mini-game/develop/guide/open-ability/feed/customer-access-guide)：27.5%/16.8% 数据、scene 3041 判定、reportScene 7001、预加载风险提示原句
- [复访版-接入指南（抖音开放平台）](https://developer.open-douyin.com/docs/resource/zh-CN/mini-game/develop/guide/open-ability/feed/minigame-feedpush-setting-guide)：storeFeedData 参数、免服务端托管约束、百炼英雄订阅激励案例
- [推荐流直玩游戏能力 FAQ（抖音开放平台）](https://developer.open-douyin.com/docs/resource/zh-CN/mini-game/develop/guide/open-ability/feed/faq)：「不存在相关就绪数据」报错说明
- [Deep Linking for Developers（Branch Help Center）](https://help.branch.io/developer-hub/technical-deep-linking-for-developers)：deferred deep linking 定义
