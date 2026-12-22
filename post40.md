---
title: 埋点与 AB 实验基建搭建
category: 代码解析
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 10-26 开始接埋点，三周里从友盟扩展包换到实丰 SDK，从硬编码 A 组走到真 AB 测试。这条线的坑有一个共同点：埋点、AB、gm 这些观测工具自己也是线上产物，会反过来污染要观测的数据。

## 一、append 进 game.js 的接入方式没有校验

第一版友盟接入走 Cocos 扩展包：`packages/uma/main.js` 在构建结束后读 `build/game.js`，往文件尾追加两行 `require` 再写回。能用，但「SDK 加载没加载、加载在哪个位置」全靠运气，构建日志里看不见。11-04 接实丰 SDK 时爆雷（`d359ade7`）：`sfdata` 要求在引擎 `window.boot()` 之前初始化并挂上 `window`，append 到文件尾天然违反，而 append 流程对此毫无报错。

改法是放弃拼接，用构建模板整个接管 `game.js`：

```js
// build-templates/bytedance/game.js
require('./sfdata.js');
window.sfdata = globalThis.sfdata;
window.uma = require('./utils/umtrack-tt-game/lib/uma.min.js');
require('./utils/sfzt.js');
// ...cocos 引导...
window.boot();
```

同时 CI 加了断言：各平台 SDK 文件存在、`sfdata` 的 `require` 位置必须在 `window.boot()` 之前、`window.sfdata` 赋值语句存在，缺一项直接 throw。此后每次打包，SDK 加载顺序由机器把关，不再靠肉眼 diff 构建产物。

## 二、AB 分组先关后开，切组撞上清档竞态

`SysAbGroup` 上线时 `abVersionList` 写死 `['a']`——所有人进 A 组，实验系统等于关着。11-18 `799ec573` 打开远端配置读取，地形地图按分组拆包：`Group/TerrainMaps` 和 `GroupB/TerrainMaps` 各放一份 5434 行的关卡 JSON。打开后马上遇到下一个问题：切组必须重置存档，否则 B 组用户带着 A 组的进度跑，数据全废。gm 面板加了删云存档切 AB 包，但删档撞上了竞态：删除请求发出的同时，之前的上传还在飞，旧档被写回云端，删了等于没删。

修复的思路是给删档排个顺序（`996192b3`）：

```ts
// CloudSavesHelper.del()，上传请求会先进入 pendingUploads 队列
const wasUploadEnabled = this.isCloudUploadEnable;
this.isCloudUploadEnable = false;
// 等旧档上传结束后再清云档，避免在途请求把旧档写回
await Promise.all(this.pendingUploads.map(r => r.catch(() => null)));
const res = await NetHelper.postJson(HOST + "/appGameFile/saveOrUpdateGameFile", data);
if (!res || res.code !== 200) {
    this.isCloudUploadEnable = wasUploadEnabled;
    return res;
}
```

删除前先等队列清空、关掉上传开关，失败回滚开关；`debug-save-ab.test.cjs` 152 行把删档时序锁住。gm 入口本身也收口成 `canUseGM()` 双闸门：enableGM 配置和 isDevelop 环境同时为真才放行，四个组合用一个 vm 测试锁死。毕竟能删用户云档的工具，不能只靠一个 `isDevelop()` 判断。

## 三、Cocos 的正门和 GrowthBook 的稳定分桶

绕开官方通道自己改产物，出了错没法验证。Cocos 官方文档对自定义构建模板的定义是「构建结束后，build-templates 目录下所有的文件都会自动按照对应的目录结构复制到构建生成的工程中」，`game.ejs`、`game.json` 还有专门的融合处理——改构建产物这件事官方本来就留了正门，拼字符串是走野路子。

成熟实验平台默认就保证了分桶稳定。GrowthBook 的 FAQ 写明 SDK 用确定性哈希保证同一用户永远分到同一组，匿名用户的 deviceId「持久化在 cookie 或 local storage」里；Firebase A/B Testing 的分桶基于 Analytics 实例 ID。我们的 registerVersion 永久固定加先落盘再埋点（见上篇《分版本埋点实现》），和这些平台是同一条不变量。

## 心得

观测基建的每个环节都要防自己污染数据：SDK 加载顺序交给 CI 断言而不是构建日志，AB 开关与清档时序各配一个测试，gm 入口用双闸门。埋点数据出问题时，先怀疑观测工具本身——它和业务代码一样会出错，而且出错时没有别的埋点替它报警。

## 参考

- [自定义构建模版 - Cocos Creator 3.4 文档](https://docs.cocos.com/creator/3.4/manual/zh/editor/publish/custom-project-build-template.html)：build-templates 构建后自动复制进产物
- [FAQ - GrowthBook 文档](https://docs.growthbook.io/faq)：确定性哈希分桶，deviceId 持久化
- [Firebase A/B Testing](https://firebase.google.com/docs/ab-testing)：基于 Analytics 实例 ID 的实验分桶
