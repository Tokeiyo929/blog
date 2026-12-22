---
title: GameNexus 打包流水线实现
category: sdk
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 10-9 用 `f5fe3ec6` 一次落地 94 文件的 GameNexus 打包流水线，把渠道配置从源码替换改成构建产物注入；三天内 `b4cc7f98` 补上版本化环境变量与 Jenkins 单 job 调用。铁律一条：只注入产物，不改源码。

## 一、给每个渠道改一遍源码

旧流程把渠道信息写死在 `assets/Root/Script/Platforms/ChannelConfig.ts`——136 行里塞着 `ChannelBuildEnv`、`enableGM`、`isVestPackage`、字节和微信两套 SDK 的 appKey。打一个渠道包，就得改这个文件、重新构建、再改回来。源码被构建流程改动后，工作区里别人的未提交改动随时可能被覆盖；出的包和不改源码的那份对不上，出问题也没法用 commit 复现。

`f5fe3ec6` 直接删掉 `ChannelConfig.ts`，换成构建后往产物里注入 `globalThis.__CHANNEL_CONFIG__`，游戏侧只读泛型读取器：

```ts
RuntimeChannelConfig.getString("version")
RuntimeChannelConfig.getStringArray("ads.rewardedVideoIds")
RuntimeChannelConfig.getObject("sdk.internalAnalytics")
```

渠道值全在 `ci/profiles/<channel>/profile.json`，脚本里不硬编码；注入完校验，`ci/output/<run-id>/` 下产出 `result.json`、`artifacts.json`、`run.log`、`cocos.log` 四件给 GameNexus/Jenkins 消费。被注入的 tracked 文件在跑完前恢复到原状——源码始终干净，工作区里用户自己的改动不会被冲掉。

## 二、把约定写进目录结构和不变量

`ci/run.ps1` 只做调度，业务逻辑放 `common/` 和 `platforms/`；实质模块再下沉到 `common/tools/<tool>/`、`platforms/<platform>/tools/<tool>/`，阶段脚本只当转发器。渠道数据进 profile，上传凭证也进 profile（微信 `wechatPrivateKeyPath`、字节 `bytedanceUploadEmail`/`bytedanceUploadPassword`），上传只认 `profile.uploadEnabled` 一个开关，不加命令行跳过参数。

10-12 的 merge `8829c015` 把 `codex/gamenexus-ci-build-flow` 这条线并进主分支，10-13 的 `b4cc7f98` 补两处关键约束。一是 Cocos 路径只认与 `profile.cocosCreatorVersion` 匹配的版本化变量（`COCOS_CREATOR_2_4_11`），缺失或无效直接失败，不加通用兜底；查找工具 `ci/tools/find-cocos-creator.ps1` 单独放在流水线外，不被 `run.ps1` 调用。二是 Jenkins 走单个参数化 job，`PLATFORM` 选择参数传给拉 profile 和打包两步，不再一个平台建一个 job。

## 三、产物注入不是我们发明的

12-factor 的 build/release/run 章节写得直白：三个阶段严格分离，release 是「build + config」的合成物，一旦生成就不可变；运行时改代码没法回传构建阶段，所以不允许。我们的 `ci/output/<run-id>` 就是 release——渠道配置在构建后注入产物，而不是回头修改源码，和这条原则同构。

GitLab CI 的 job artifacts 是另一个现成对照：官方文档定义它是作业输出的文件和目录归档，可包含 build output 和报告文件，后续作业取的是这份产物副本，不是源码改动。我们那四件 JSON/日志契约走的是同一条路——把构建结果和元信息当产物传递，让 Jenkins 消费产物而不是读源码。

## 心得

这套流水线最硬的约束是「不碰源码」，其余规则都围着它转：渠道值进 profile、注入放构建后、tracked 文件跑完恢复、Cocos 路径严格失败而不兜底。兜底最危险——版本变量随便找个 Cocos、本地 fallback 悄悄顶上，打包当场能过，出的包却和 profile 声明的对不上。版本变量缺失或无效时直接失败，不出包。

## 参考

- [The Twelve-Factor App — Build, release, run](https://12factor.net/build-release-run)
- [GitLab CI job artifacts](https://docs.gitlab.com/ee/ci/jobs/job_artifacts/)
