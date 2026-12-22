---
title: 分版本埋点实现
category: 代码解析
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 10-28 接入埋点，11-19 `a3e73b61` 收口成「分版本埋点」：事件值的版本前缀不再跟随当前包体，固定成用户注册时的版本。起因是升级拆桶和 AB 回退重置两处静默的坑，都出在存档和埋点的交界处。

## 一、同一个用户被拆进两个版本

埋点走双通道，其中 SF 通道的事件值统一带版本前缀。当时的写法直接读当前渠道版本（`TrackService.ts` 的 `getSfValue`）：

```ts
private getSfValue(value: string): string {
    return `${RuntimeChannelConfig.getString("version")}_${value}`;
}
```

当时觉得按当前版本打前缀天经地义——数据天然按包体版本分组，还能顺带看每个版本各自的表现。但用户会升级：同一个用户第 1 天上报 `1.0.0_retention_1`，升级后第 2 天上报 `1.0.1_retention_2`，留存曲线从中间断开，按任一版本筛选都不完整。跨版本的对比问题，正是按版本分组本身引入的。

比拆桶更糟的是重置。注册版本存在 AppModel 里，但 `setAbRegisterInfo` 每次都无条件覆盖——AB 配置加载失败回退默认组时（`799ec573` 之后 AB 白名单已从硬编码 `['a']` 打开为真实配置），用户的注册版本也跟着被冲掉重新归桶。时机上还有个洞：注册发生在 `await` 加载 AB 配置之后，首条埋点可能赶在注册落盘之前发出。11-06 `a20f48d8` 还修过一个同类时机 bug：`getRuntimeStage` 优先返回 `lastRuntimeStage`，玩家退出战斗后，`lv_until`、`day_until` 全部挂到上一场打过的关卡上，而不是玩家当前所在关卡。

## 二、注册版本永久固定，先落盘再埋点

`a3e73b61` 的修复分两处。不变量写进 `AppModel`：

```ts
@DirtyData
public setAbRegisterInfo(abVersion: string, registerVersion: string) {
    this.data.abVersion = abVersion || "";
    // 注册版本永久固定，AB 回退或切组不能重置用户所属的统计版本。
    this.data.registerVersion = this.registerVersion || registerVersion || "";
}
```

`abVersion` 随实验切换，`registerVersion` 一旦有值就不再被覆盖——用户属于哪个统计版本，从注册那一刻定死。时序则反过来：`SysAbGroup.ensureStaticDataConfig` 先注册、先 `saveLocalStorage()`，再去 `await` 拉远程 AB 配置，注释写明「云存档已恢复；首条埋点前落盘，避免退出后升级重新归桶」。`getSfValue` 同步改读注册版本。

配套三件：167 行的 `tools/tests/analytics-register-version.test.cjs` 用 `ts.transpileModule` 把 AppModel、SysAbGroup、TrackService 的真源码转进 vm 沙箱，模拟 `cc.sys.localStorage`，专门验证 AB 回退和切组都不动注册版本；`996192b3` 给 gm 面板加「删云存档切 AB 包」，测归桶时把云存档一起清掉，免得旧存档把测试号钉回旧桶；`getRuntimeStage` 改成 `Math.max(lastRuntimeStage, 当前关卡)`，进度事件不再挂错关。

## 三、Segment 和 GA4 的成熟做法

Segment 的 analytics.js 文档把这套规则写成了默认行为："Analytics.js automatically retrieves an `anonymousId` from `localStorage` or assigns one for new visitors, and then attaches it to all Page and Track events"——身份在首次接触时确定，之后附着到所有事件，不随页面刷新、不随 SDK 版本重算，只有显式 `reset()` 才换。GA4 同理：`app_instance_id` 按安装生成、每个安装各不相同，官方还特别提醒别把它和全局的 `firebase_app_id` 混淆，session 归因要求事件必须带上这个稳定 ID。

我们的注册版本是身份的一部分：它回答的不是「事件从哪个包发出」，而是「这个用户进的是哪个统计分组」。成熟 SDK 用 cookie 和 localStorage 保住这个字段，我们用本地存档加「先落盘再埋点」的时序保住它，机制不同，保证的是同一件事：注册版本定了就不再变。至于 10-28 第一版埋点里那些数值口径的反复（白天时长阈值收成 9 档、引导事件改 `trackOnce`、激励视频进度白名单从 5 个值收成 3 类），和身份无关，是事件口径本身的反复调整。

## 心得

埋点的坑大多不在「发没发」，在「发给谁」。版本前缀跟随当前包，升级就把用户撕开；注册版本跟着 AB 回退走，回退就重新归桶。把「分组身份注册后不变」写成代码约束和断言测试，后续主要是事件口径的调整，和身份无关。

## 参考

- [Analytics.js Source（Twilio Segment 文档）](https://segment.com/docs/connections/sources/catalog/libraries/website/javascript/)：anonymousId 从 localStorage 检索或首次分配并附着到所有事件的原句
- [Verify implementation（Google Analytics Measurement Protocol）](https://developers.google.com/analytics/devguides/collection/protocol/ga4/verify-implementation)：app_instance_id 按安装生成、与 firebase_app_id 的区别
