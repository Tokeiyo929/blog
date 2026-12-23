---
title: Android 16KB 页对齐：手解 ELF PT_LOAD、NDK opt-in 与 zipalign 双保险
category: sdk
date: 2026-12-23
project: 地球防卫队
---

Android 15 起设备物理页大小从 4KB 换成 16KB，官方文档把话说死了：「all apps targeting Android 15 (API level 35) and higher must support 16 KB memory page sizes on 64-bit devices on Google Play. Starting February 1, 2027, if your app updates don't support 16 KB memory page sizes, you won't be able to release these updates.」——对齐不再是优化项，是上架资格。地球防卫队 11-27 `4a8260f3` 一次提交把这件事做成了三层：编译端 opt-in、验证端手解 ELF、兜底双保险。

## 一、编译端：NDK r27 的显式开关

`ci/platforms/android/tools/ci.init.gradle:8` 加了一行 CMake 参数：

```text
// NDK r27 requires this opt-in for 16 KB-compatible ELF load segments.
android.defaultConfig.externalNativeBuild.cmake.arguments '-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON'
```

官方文档的版本分界是：「NDK version r28 and higher compile 16 KB-aligned by default」，r27 及以下要自己动手——要么链 flag（`-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384`），要么走 CMake/ndk-build 的 flexible-page-sizes 开关。r28 没出就升，Cocos 原生工程的依赖链经常拴在特定 NDK 上，opt-in 是阻力最小的路。

## 二、验证端：不信任打包链，逐个 so 手解 ELF

真正防翻车的是 `tools/page-size/verify.ps1`：解包 APK/AAB 的 ZipArchive，对每个 `lib/(arm64-v8a|x86_64)/*.so` 手写 ELF64 解析。校验 magic（`\x7FELF`）+ ELFCLASS64 + 小端后，读 `e_phoff`（文件偏移 32）、`e_phentsize`（偏移 54）、`e_phnum`，遍历 PT_LOAD（`p_type==1`）做三连判（`:39`）：

```text
if ($alignment -lt 16384 -or ($alignment -band ($alignment - 1)) -ne 0 -or
    ($fileOffset % $alignment) -ne ($virtualAddress % $alignment)) {
```

对齐值必须 ≥16384、必须是 2 的幂、文件偏移与虚拟地址对同一值取模必须相等——三个条件各挡一种脏产物：旧 4KB 链接的库、伪造对齐值的库、头改了但段没重排的库。为什么不用现成工具直接信？官方自己也发了 `check_elf_alignment.sh` 让人工逐 APK 跑，README 的回答是把这套人工检查固化进 `verify.ps1:28` 的出包链，且明确覆盖「third-party libraries and feature modules」——引擎 SDK 塞进来的第三方 .so 恰恰最容易漏。验证器自身也被测：`tests/ci-android-page-size.ps1:43` 起六个 fixture 用 `New-Elf` 现场构造假 so，16384 与 65536 必须通过，4096、24576（非 2 的幂）、16384 但地址错位各以「16 KB page alignment failed」失败，`:57` 还专门验 feature 模块里的第三方库。README 同样给了诚实边界：「These static checks do not replace a runtime test on a device with a confirmed 16 KB page size.」

## 三、兜底：AAB 声明与 zipalign 复查

包级再加两道：AAB 必须声明 `PAGE_ALIGNMENT_16K`（`bundletool dump config --bundle=<my.aab> | grep alignment` 可见），APK 必须过官方验证命令 `zipalign -c -P 16 -v 4`。两道闸不是多余的，官方文档专门写了这个坑：「In AGP version 8.3 to 8.5, apps are 16 KB aligned by default. However, bundletool does not zipalign APKs by default. So, the app may appear to work, but when built from a bundle in Play, it won't install.」——本地直装 APK 一切正常，Play 从 bundle 重建出来的包却装不上。本地能跑和上架能装之间隔着 bundletool 的重建，任何一层没验，问题都会在上架那一步才爆。

回头看这次提交：r28 会把第一层 opt-in 变成默认，但后两层不会过时——只要 Play 还从 AAB 重建 APK，ELF 逐库校验和 zipalign 复查就还是装机前的最后两问。三层合起来回答的是同一句话：别等玩家装不上才发现，问题在出包链里就该被拦下。

参考：Android 官方 [16 KB page sizes 指南](https://developer.android.com/guide/practices/page-sizes)、[zipalign 工具文档](https://developer.android.com/studio/command-line/zipalign)。
