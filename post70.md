---
title: 打包 CI 的跨项目复用实现
category: "[代码解析]"
date: 2026-12-22
project: 地球防卫队
---

地球防卫队接入打包 CI 时没有重写：GameNexus 流水线从炮塔大作战原样复制，SKILL.md 和 598 行的 flow-guide.md 一字未改，ci/ 下 80 个文件 57 个零改动。第二个项目落下去之后，23 处差异和 10 个新增长在哪，一条为 16 KB 页大小新长的检查器长什么样，是下文的内容。

## 一、复制 80 个文件，改 23 个，加 10 个

skill 文本零改动的证据很直接：earth 仓库里的 SKILL.md 开头仍写着 "TowerCar `ci/` packaging scripts"——文档连"这是炮塔大作战的流水线"都没改。CI 脚本本体做了逐文件 diff：towercar `ci/` 共 80 个文件，earth 中一字未改的 57 个（71%），有差异的 23 个，earth 独有的 10 个。差异集中在适配点：`run.ps1` 全部改动只有一行——

```powershell
- [ValidateSet('web-mobile', 'wechatgame', 'bytedance')]
+ [ValidateSet('web-mobile', 'wechatgame', 'bytedance', 'android')]
```

`wechatgame/build.ps1` 的差异是入口候选删掉一个 `project.config.json`。真正的新增全是项目差异面：`platforms/android/` 整个平台、`Jenkinsfile.android`、`build-config.json`、三个新 profile（android-local-test、android-play-catalog、ChenGuangJiHua）、开屏工具 startup-splash、AB 配置注入 analytics.ps1、logo 尺寸处理和 web 兼容层各一个文件。

共享逻辑本体复制而不是抽包，规范靠这份零改动的 skill 文档对齐。Gradle 官方文档对复制构建逻辑的评价很硬："Copying this logic into every build script makes it hard to change consistently"，所以推荐 convention plugin 抽成 build-logic；我们没引那套基础设施，代价是两个仓库的 `ci/common` 靠人工保持同步，收益是每个项目完全自治、不背共享仓库的版本协调。差异被压进 profile 和平台层后，同步面只剩被改的 23 个文件。

## 二、Android 平台是七步提交链长出来的

towercar 只有 web、微信、字节三个平台；earth 的 android 平台不是一次建完的。提交链逐级生长：`aa10a691`（11-12）APK+AAB 打包起步，11-13 登录两连，`cb3a1024`（11-17）支付，`2cb7d5c8`（11-19）广告，`f775c195`（11-23）归因，`4a8260f3`（11-27）16 KB 页大小检查，`a3ea9e96`（12-16）Android 发包检查接入。每一步都在平台层加工具，没动过公共层，新增支付不回调流水线。

16 KB 那次（`4a8260f3`）改动最深。NDK r27 起构建打开 `ANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON`，校验器拒绝任何打包进 APK/AAB 的 arm64-v8a/x86_64 共享库 PT_LOAD 对齐低于 16 KB——明确写了"including third-party libraries and feature modules"，第三方 SDK 和动态特征库一并进检查范围；AAB 必须声明 `PAGE_ALIGNMENT_16K`，APK 跑 `zipalign -c -P 16 -v 4`，结果落进 `androidVerification` 字段。检查器是 PowerShell 手解 ELF：从 zip 里取出每个 .so，校验 `\x7fELF` 小端 ELF64 头，逐个读 program header 的对齐值。官方文档给的检查法逐条对应：llvm-objdump 看 LOAD 段 align 不低于 2**14、zipalign 同参数校验。README 里也留了诚实的一句：静态检查不替代 16 KB 真机上的运行时测试。

Jenkinsfile.android 把凭证做成了 all-or-nothing：KEYSTORE、STORE_PASSWORD、KEY_PASSWORD 三个 credential ID，配了任意一个但缺另一个就直接 error('Release signing requires all three credential IDs.')，不落到"用默认签名先打出来"。外加 skipDefaultCheckout、禁并发、90 分钟超时、构建记录只留 20 次。

## 三、开屏的两条链

开屏处理走了两个相反方向。`df391644`（11-19）"disable Cocos startup splash on all platforms"：新增 `ci/build-config.json`、62 行的 `disable.cjs`，配了专门的回归测试；引擎自带开屏在所有平台一律关掉。自定义开屏走注入：profile.json 里 `androidStartupImagePath: "Startup.png"`，`profile-bundle.ps1` 统一把 profile 里的相对路径解析成 `*Resolved` 字段，android 的 configure 工具只认解析后的值。引擎的图用代码关，渠道的图用配置进。

## 四、代价

复制复用的账要算全。其一，规范文本零同步：SKILL.md 里 TowerCar 字样至今留在 earth 仓库，引用对象已经错位，靠读者自行脑补"换成当前项目"；flow-guide.md 598 行原样保留，两个仓库哪天漂移了没有机制能发现。其二，`4a8260f3` 顺手把 1.5 GB 的 `local.7z` 提交进了仓库，至今还在版本库里——16 KB 检查器防得住第三方库的对齐，防不住打包者把本地产物卷进提交。流水线检查的是产物，不是提交卫生；这一条目前靠自觉。
