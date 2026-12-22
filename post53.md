---
title: 微信存储桥空存档判定
category: "[代码解析]"
date: 2026-12-22
project: 兽人
---

《兽人》（Horde Gates）微信小游戏 `0.0.2` 首次启动在开发者工具模拟器里抛 `InvalidDataException: Campaign save is empty: horderush.campaign`，新账号被当成坏档挡在启动页。修复只改了 `CampaignStorage.jslib` 的缺键判定，重建上传后总包 16,084,366 字节、主包 1,185,149 字节，第 1 关检查点写入通过。

## 一、新账号为什么被判成损坏存档

初版 `401d4346` 的 WebGL 存档桥只有一句判定：`localStorage.getItem(key)` 返回 `null` 才算没有存档，其余原样交给 C# 的 `CampaignFile.Parse`。这个假设在浏览器里站得住——WHATWG 的 `Storage.getItem` 规范写明缺键返回 `null`，Web 端和编辑器端都没出过问题。

微信小游戏把 `localStorage.getItem` 透传给了 `wx.getStorageSync`，缺键返回空字符串 `""`。`CampaignFile.Parse` 收到 `""` 后 `JsonUtility.FromJson<CampaignSave>` 返回 `null`，于是抛出上面那条异常。`work/wechat-localtest/devtools-evidence/horde-runtime-probe-02.json` 留了现场：引擎已跑到 120 帧、241 次 draw，随后启动中断，新档根本没机会建立。

## 二、用键列表区分「没有档」和「档坏了」

`40fd5de8`（12-07 11:14）把判定收紧了：只有空串且微信存储键列表里查不到这个键，才返回 0 表示新档。

```javascript
if (value === null || (value === "" && typeof wx !== "undefined" &&
    typeof wx.getStorageInfoSync === "function" &&
    wx.getStorageInfoSync().keys.indexOf(key) < 0)) {
    return 0;
}
```

关键在于没有把空串一律当缺键：键在列表里而内容是空的，仍然送进 `Parse` 报损坏；`wx.getStorageInfoSync` 或读写抛异常时，`statusPointer` 写 1，C# 侧抛 `IOException: Cannot read campaign save`，不会把一次存储故障误当成新账号开档。

同一提交新增的 `tests/CampaignStorageChecks.cjs`（61 行）用 `vm.runInNewContext` 在 Web 与微信两套 `localStorage` 沙箱里跑同一份 jslib，核对缺键开新档、合法存档往返、已存在空档仍可见、写失败保留原数据和读失败标 `status=1`。同族的另一处修补是 `6e230ccb`（12-16）给 `HordeRushLoadCampaign` 加 `__deps: ['$IDBFS']`，保证 Web 端 preRun 挂载 IDBFS 时这个函数不会在链接期被裁掉。

重建上传的 `0.0.2` 回执是总包 16,084,366 字节、主包 1,185,149 字节（修复前 16,073,878 / 1,185,032），CI 任务 `horderush-localtest-wechat-storage` 的包预算检查通过。`horde-runtime-probe-release.json` 记下关闭新手引导后的检查点 `beforeLength: 12544 → afterLength: 12579`、`changed: true`。

## 三、成熟存储层怎么定义「不存在」

WHATWG 规范把 `Storage.getItem` 的缺键返回值钉成 `null`，这是初版的依据；Redis 的 `GET` 在协议层分 `Nil reply` 与 `Bulk string reply`，空字符串是 key 存在时的合法值，各语言客户端的类型也写成 `string | null` 或 `Option<String>`。微信自己的 `wx.getStorageInfoSync` 返回 `keys: Array.<string>`，把「键是否存在」交给独立接口回答，不混进读值结果里。实现里读值判空，判存在查 `keys`。

Emscripten 文档还要求显式链接 IDBFS：默认只包含 MEMFS，IDBFS 必须用 `-lidbfs.js` 显式链接，且 `FS.mount(IDBFS)` 与 `FS.syncfs(true, cb)` 要在 `main()` 之前的 `Module.preRun` 里完成。`HordeRushLoadCampaign__deps: ['$IDBFS']` 是在 Unity 的 JS 库依赖图上做同一件事。

## 心得

一个空字符串把首次启动卡死，根因是宿主把缺键编成了空串。改动只在 jslib 按 `keys` 判定，加双端沙箱测试钉住行为。未覆盖：目前只在开发者工具模拟器里跑通第 1 关与检查点写入，真机玩法、广告和支付仍待渠道验收。

## 参考

- [Storage.getItem（WHATWG HTML 标准）](https://html.spec.whatwg.org/multipage/webstorage.html)：缺键返回 `null` 的规范条款
- [GET（Redis 命令文档）](https://redis.io/docs/latest/commands/get/)：`Nil reply` 与 `Bulk string reply` 的区分、客户端返回类型
- [wx.getStorageSync / wx.getStorageInfoSync（微信小游戏文档）](https://developers.weixin.qq.com/minigame/dev/api/storage/wx.getStorageInfoSync.html)：`keys`、`currentSize`、`limitSize` 字段
- [Filesystem API（Emscripten 文档）](https://emscripten.org/docs/api_reference/Filesystem-API.html)：IDBFS 显式链接与 `preRun` 挂载
- 项目内：`HordeRush-RE/Assets/Plugins/WebGL/CampaignStorage.jslib`、`tests/CampaignStorageChecks.cjs`、`notes/restoration-checklist.md` 微信测试构建小节
