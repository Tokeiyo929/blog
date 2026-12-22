---
title: 微信小游戏包体瘦身流水线
category: 代码解析
date: 2026-12-22
project: 地球防卫队
---

《地球防卫队》上微信小游戏前，源码树里 208 个预制体共 272MB，主包上限只有 4MB。11 月到 12 月，包体逼我们改了三回：预制体瘦身、资源分包、图片压缩，最后沉淀成 CI 上的质量预算流水线。

## 一、预制体落地就是 7.8MB，移植把编辑器状态整个序列化了

2026-10-30 初始提交 `a25eb4c9` 把 Unity 版工程整体移植进 Cocos Creator。为了保证界面和 Unity 版一致，移植工具把 Unity 侧的视图状态整个序列化进了自定义组件：PageMission.prefab 落地即 7,785,675 字节，其中 `UnityEngine.Animator` 键下的一组 views 数据独占 2.24MB。当时没人觉得这是问题——工程能跑，体积没人看。

微信的主包上限逼我们回头看。三次瘦身都在 11 月初：`7550c122`、`12378d5c`（11-05）分别删掉 114 万、72 万行重复记录，`8b536b63`（11-06）处理 PageMission 时又删了 40 万行。做法是让视图数据在运行时由代码重建、不再序列化落盘，预制体里只留布局。瘦身前（`8b536b63^`）全库 208 个 prefab 共 272,353,467 字节，现在（12-22）是 88 个共 25,561,972 字节。源码树从 272MB 降到 25.6MB——但仅靠它，主包还是超。

## 二、分包：挪资源出主包，再把 wasm 拆走

Cocos Creator 里 assets 下每个顶层目录可声明成一个 bundle，构建时对应微信分包；`resources` 目录默认进主包，挪出去就从主包摘走了。11-02 一天三连：`59a481e5` 把音频从 resources/audio 挪到顶层 Sound，`839289e0` 把图片拆进 Icon/IconFish、IconGun 等子包，`c7a4c7bf` 把场景和脚本挪进 Root。

微信文档《使用分包》划定了边界：「subPackages 配置路径外的目录将被打包到主包中」。拆完资源，主包里剩下的就是引擎本身。`dcfa5bdb`（11-06）在构建脚本里补了一行，只对 wechatgame 平台生效：

```ts
$config.packages[$Platform].wasmSubpackage = $true;
```

wasm 进分包后，主包压力才真正卸掉；`88ae15ec`（11-13）的构建记录确认分包完成。

## 三、图片：限色重绘，预算花在质量分上

12 月中旬（12-16）一天三连图集重组：`c8488a9a` 按实际绘制顺序重组、`a92e6fcc` 合并皮肤摇杆图集、`57b04f39` 复用九宫格按钮图标清理 54 张冗余，省的是纹理内存；真正压包体的是限色重绘加压缩管线。`a3ecad00`（12-17）用 Lovart 把 61 张图按限色方案重绘，PNG 从真彩色降到 64 色，`48cbef3d` 修正其中 15 张。这条路线对标 pngquant：Median Cut 量化调色板，再用 Voronoi（K-means）迭代校色。

我们没有直接上 pngquant，而是把它的思路装进了构建。`extensions/image-compress` 插件串了两道 job：tinify 先做无损压缩，png_quality 评估有损候选。质量分的排序核心是这句：

```python
def efficiency(key):
    info, _, _, copies = groups[key]
    gain = info["before"]["excess"] - info["alternativeScore"]["excess"]
    # Same artwork across subpackages only improves once, but costs multiple copies.
    return -gain / max(1, info["costBytes"] * copies), key
```

`gain` 是像素超额加权和的下降量，`copies` 是这张图在几个分包里各占一份拷贝。同一张图换一次调色板所有拷贝同时变小，但每一份都计成本——第一次评估没算 copies，预算全花在了重复图上，这条注释就是那次踩坑换来的。`select_upgrades` 按效率贪心花预算：装得下就替换，装不下就标 `budgetLimited`。每次构建的额外预算写在 `image-compress.config.json` 里，512,000 字节起。

## 四、守得住，因为决策写在构建里

预制体修复是一次性的，分包是目录结构的不变量，图片管线是每天构建都在跑的决策。报告落在 `temp/image-compress.report.json`：每张图的质量分、copies、是否 `budgetLimited`、有没有更优替代（`noQualifiedAlternative`）。改坏配方，报表第一个知道。

对照成熟方案：pngquant 官方手册的批量命令 `pngquant 256 *.png` 走的就是调色板量化路线；oxipng 自述为「multithreaded lossless PNG/APNG compression optimizer」，我们 tinify 那步与之同属无损压缩一类。

包体和别的质量不一样：它不报错，只在某天上传时失败。这三件事的守门人都在构建里——报表、目录结构、质量分。

## 参考

- [使用分包（微信开放文档）](https://developers.weixin.qq.com/miniprogram/dev/framework/subpackages/basic.html)
- [pngquant](https://pngquant.org/)
- [oxipng（GitHub）](https://github.com/oxipng/oxipng)
