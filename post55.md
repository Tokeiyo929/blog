---
title: WebGL 小游戏导出与存档实现
category: 优化
date: 2026-12-22
project: 厨房大逃亡
---

《厨房大逃亡》用 Unity 2021.3.45f2 导出微信/抖音小游戏，11-24 起修掉长路径、压缩卡死、假成功与存档丢失，CI 加离线数据包闸机。

## 一、构建先挂在 Windows 路径与 Unity 2021 的错配上

CI 为 web-mobile、wechatgame、bytedance 三个目标各复制一份工程到构建目录，Windows 上旧工作区清理直接撞上 260 字符路径上限。`416a40360` 给 `Remove-Item` 的目标加上 `\\?\`（UNC 用 `\\?\UNC\`）前缀；SDK 压缩包顶层的 `minigame-tuanjie-transform-sdk-$revision` 目录又叠了一层长路径，`a5fa24d7a` 改成逐条剥掉前缀解压到 `$sdkDirectory`，manifest 依赖统一写 `file:../sdk`。两条都在减小路径长度，没去改宿主的注册表。

Unity 2021.3.45f2 与较新微信 SDK 的组合另有三处不兼容。`7d7cebe9c` 把 `nameFilesAsHashes = true` 收进 `#if UNITY_2022_1_OR_NEWER`，注释写明 Unity 2021 在干净构建里按哈希命名会耗尽 Bee 的重生成轮次；`72229735e` 关掉 SDK 的 `brotliMT`，避开离线导出时多线程压缩卡死；`bdbe875c1` 发现 LTO 下 `_main` 没被显式导出，在 `prepare.ps1` 里改 SDK 源码并加了一道数量护栏：

```powershell
$converter = Join-Path $sdkDirectory 'Editor/WXConvertCore.cs'
$mainExportGuard = '(?m)^#if UNITY_2021_2_5(?=\r?$)'
if ([regex]::Matches($converterSource, $mainExportGuard).Count -ne 1) {
    throw 'The WeChat SDK Unity 2021 entry-point guard changed.'
}
$converterSource = [regex]::Replace($converterSource, $mainExportGuard, '#if UNITY_2021_2_5 || UNITY_2021_3')
```

SDK 升级后如果这行 guard 变了，补丁会直接失败，而不是静默产出一个进不去入口的包。

## 二、SDK 报成功也可能是坏包，存档也会跟着丢

SDK 把超分包改成 CDN 模式后仍会报导出成功，这条记在 `ci/VALIDATION.md` 里。11-24 `146065a2d` 给 `build.ps1` 加了离线数据包检查，要求 `data-package/*.webgl.data.unityweb.bin*` 非空，并在 `test-headless-build.ps1` 补了负例：缺这个文件时构建必须抛 `missing the offline data-package payload`。11-30 `e6ad911c5` 再补 `EnsureWechatBundledData`，从 `game.js` 正则取 `DATA_FILE_MD5`，把 `<md5>.webgl.data.unityweb.bin.br` 复制进 `data-package/`，并把 `loadDataPackageFromSubpackage: false` 改成 `true`；`9bae9a5ea` 则把 `webgl.wasm.symbols.unityweb.br` 等诊断符号移到 `debug-symbols/`，搬之前先确认 `project.config.json` 的 `packOptions.ignore` 已排除或 JS 没引用它们。

WebGL 设置还会在几次导出之间互相污染。`0fdf1e8be` 先尝试重置模板和压缩格式，下一笔 `30a917fd8` 整个回退；`2c3a04bd6` 才补齐成五项归一化并在 `finally` 恢复：TTSDK 6.9.6 在 stock 2021 编辑器上会回退调用 Unity WebGL 后处理，残留的微信模板、调试符号或哈希命名设置必须隔离。

`83968868b` 接着修存档，把导出后 `index.html` 里的 `// config.autoSyncPersistentDataPath = true;` 取消注释，默认模板没有这行就抛异常；`b1bdd387c` 新增 50 行 `ReaMiniGameSave.jslib`，让小游戏直接读写宿主 storage：

```javascript
getHost: function () {
    if (typeof tt !== 'undefined' && typeof tt.getStorageSync === 'function') return tt;
    if (typeof wx !== 'undefined' && typeof wx.getStorageSync === 'function') return wx;
    return null;
}
```

`ReaGameState.cs` 在 `UNITY_WEBGL && !UNITY_EDITOR` 下通过 `[DllImport("__Internal")]` 调 Has/Save/Load/Delete，统一 key `tangbing.rea_save`；有小游戏 storage 时先走它，否则回落原来的 `File.Replace` 原子写。

## 三、Emscripten 文件系统、微信本地缓存与 Windows 长路径

Emscripten 默认把 MEMFS 挂到 `/`，「All files exist strictly in-memory, and any data written to them is lost when the page is reloaded」；落盘得靠 IDBFS 的 `FS.syncfs()`，挂载时给 `autoPersist: true` 会自动同步。Unity 文档写明 Web 端 `Application.persistentDataPath` 指向 `/idbfs/<hash>`，所以 `autoSyncPersistentDataPath = true` 就是把 MEMFS 改动同步到 IndexedDB。小游戏运行时连这套文件系统都不保证持久，才需要 `ReaMiniGameSave.jslib` 直接对接宿主。

微信小游戏《本地缓存》列了两条限额：`wx.setStorageSync` 单 key 上限 1MB、单用户单游戏总上限 10MB；存档按用户隔离，随代码包一起清理。存档只占 `tangbing.rea_save` 一个 key，读写都包在 try/catch 里，失败返回 0 回落文件写。Windows 侧，Microsoft 的 MAX_PATH 文档说明常规 API 上限 260 字符，`\\?\` 与 `\\?\UNC\` 前缀可扩到 32767，但系统层还要注册表和 `longPathAware` 清单 opt-in；CI 选择只改工程内的路径和解压布局，不动构建机配置。

`ci/VALIDATION.md` 记了构建通过不等于玩法通过，目标运行时仍需单独验收。另两处限制是 `autoSyncPersistentDataPath` 依赖 Unity 默认模板、jslib 的同步 storage 没对超过 1MB 的存档做保护。

## 心得

判定条件见 `ci/VALIDATION.md`；存档读写走 `ReaMiniGameSave.jslib`。

## 参考

- [Maximum Path Length Limitation（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation)：MAX_PATH 260 与 `\\?\` / `\\?\UNC\` 扩展路径
- [File System API（Emscripten 文档）](https://emscripten.org/docs/api_reference/Filesystem-API.html)：MEMFS 内存语义、IDBFS 与 `FS.syncfs()`
- [Application.persistentDataPath（Unity 文档）](https://docs.unity3d.com/ScriptReference/Application-persistentDataPath.html)：Web 端 `/idbfs/<hash>` 路径
- [本地缓存（微信小游戏开放文档）](https://developers.weixin.qq.com/minigame/dev/guide/base-ability/storage)：`wx.setStorageSync`、10MB 上限与隔离策略
- [wx.setStorageSync（微信小游戏开放文档）](https://developers.weixin.qq.com/minigame/dev/api/storage/wx.setStorageSync.html)：单 key 1MB 上限
- 项目内：`ci/VALIDATION.md`、`ci/common/tools/unity-sdks/prepare.ps1`、`Assets/Plugins/ReaMiniGameSave.jslib`
