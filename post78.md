---
title: 小游戏多渠道接入：二元枚举翻成登记表
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队 12-22 接入快手、支付宝、美团、快游戏联盟四个渠道，34 分钟四提交（14:57 到 15:31）。能这么快，是因为第一个提交先还了一笔旧账：平台层原先是微信/抖音的二元枚举，快手这步把它翻成登记表加配置。之后三个渠道每个只贡献一种差异形状。

## 一、二元枚举的欠账

初期只有两个渠道，`PlatformKind='wechat'|'bytedance'`，守卫写成了白名单双判定，同一句条件在 PlatformSafeArea.ts 出现两遍、RumbleLatinFont.ts 一遍，return 各不相同：

```ts
if(platform.kind!=='wechat'&&platform.kind!=='bytedance')return fallback();
```

危险的不是重复，是云档平台的二元映射走静默默认：

```ts
const kind=this.platform.kind==='bytedance'?'bytedance':'wechat';
```

任何没被识别的平台都会被当成微信，拿微信云档凭据去发请求。埋点来源同样二元（`platformCode==='wx_game'?'wechat_cloud':'bytedance_cloud'`），CI 的必填校验数组里也写死了两个平台名。接第三个渠道，意味着把这些句子全部抄写一遍。

## 二、快手把枚举翻成登记表

ca984818 没有加第三个 case，而是换了机制。守卫从「是微信或抖音吗」翻成「是浏览器吗」——黑名单挡已知的除外项，未识别的新平台一律放行尝试；识别改查登记表，一行一个渠道：

```ts
export type MiniHost='kuaishou';
const hostKeys:Record<MiniHost,string>={kuaishou:'ks'};
export type PlatformKind='wechat'|'bytedance'|MiniHost|'browser'|'unsupported';
const host=(Object.keys(hostKeys) as MiniHost[]).find(key=>
    configured?key===configured:!!root[hostKeys[key]]);
```

渠道配置 `__CHANNEL_CONFIG__.platform` 优先于 SDK 全局变量探测，构建期注入和运行时探测走同一条路。云档的静默默认改成未知平台抛异常，埋点来源从枚举改成派生（`platform.kind+'_cloud'`）。快手自己的全局叫 `ks`，引擎和游戏代码却面向 `wx` 写，构建脚本因此在引擎启动前注入引导 `root.ks=root.wx=sdk`，让微信格式的构建原样跑起来。还加了一道守卫：云档 platformCode 是 `wx_game` 或 `tt_game` 就直接抛错，渠道凭据不允许复用。

## 三、三个渠道各是三种形状

支付宝（ba09708e）只加了适配器：`alipayApi` 在 `Object.create(my)` 上补三个形状——`createRewardedAd` 别名成 `createRewardedVideoAd`，`getAuthCode` 包成 `login({code:authCode})`，`my.request` 的 `header`/`status` 拼写归一成 `headers`/`statusCode`。消费方全部只认微信形状的接口，翻译集中在这一处。

美团（1a54d6ed）麻烦在形状之外：RumbleMeituan.ts 103 行接的是平台考核任务——LX 生命周期埋点（pageView/pageDisappear）、首帧与首次操作里程碑、行为任务 `action_code_report`、复访奖励入账（保存失败回滚金额与日期）、二楼订阅。注释里钉死一条红线：访客 ID 绝不能冒充 mgc_id。融合广告是另一套 API（`createCustomAd` 点击时才创建加载），带版本门槛 12.45.200，且平台标记 `isRewardAd===false` 时退化成 60 秒观看时长判定。

快游戏联盟（76efbc12）是一个 API 对四个厂商：`quickGameApi` 把 `unionLogin`/`login` 两种入口的四种 token 拼写归一（`code||authCode||token||data?.code`）；provider.js 在运行时 `getProvider()`（`mi` 归一成 `xiaomi`）选表，每个厂商一套 appId、广告位、云档码。快手那道凭据隔离规则在这里第二次落地，只是换了机制：platformCode 是 `wx_game` 或 `tt_game` 就直接删掉 cloudSave 配置，而不是抛错。这一步还修了个构建 bug：版本注入原样写在 main.js 开头，而 Creator 签 RPK 前逐字节校验 RB_POLICY 运行时头，改成先正则定位头、再在头后插行。

## 四、成熟参考方案

SQLite 的 VFS 是把「翻译」正式化的老方案。官方文档原句：OS 接口「是一层薄抽象，提供一组公共例程，用于让 SQLite 适配到不同操作系统上运行」（a thin abstraction that provides a common set of routines for adapting SQLite to run on different operating systems）；移植到新系统的成本被定义为「只需写一个新的 OS 接口层或 VFS」（porting SQLite to a new operating system is simply a matter of writing a new OS interface layer or 'VFS'）。引擎从不直接调用系统调用，差别全部锁在 VFS 一层——和 alipayApi 只在登记表后包一层是同一件事。

WinterTC（原 WinterCG，Ecma TC55）则解释了为什么「公共形状」是常态而不是理想：这个委员会的目标是「在服务端 JavaScript 运行时之间达成某种程度的 API 互操作性，尤其是与 web 共通的那些 API」，手段是标准化一个与 web 共享的「最小公共 API」（a minimum common API shared with the web）。Node、Bun、Deno 之所以能被同一段 fetch 代码跑通，不是因为谁统一了谁，而是各自都向同一个形状收敛。小游戏生态同理：快手直接把 `ks` 别名到 `wx`，是事实标准先行；我们的适配层不过是承认它。

## 心得

渠道差异有四种形状，各进各的家：检测进登记表（一行一个渠道），形状进适配器（翻译集中一处），事实进构建配置（appId、广告位、云档码），任务进独立模块（美团式的平台考核）。判断标准是这条差异是「每个渠道都要有」还是「这个渠道特有」——前者迟早要被所有渠道问一遍，写死一个平台名就是欠一次账。

## 参考

- [SQLite — The OS Interface (VFS)](https://sqlite.org/vfs.html)
- [WinterTC — Technical Committee on Web-interoperable Server Runtimes](https://wintertc.org/)
