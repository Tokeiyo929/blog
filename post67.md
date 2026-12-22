---
title: UI 清点导出的资源映射链实现
category: "[代码解析]"
date: 2026-12-22
project: 地球防卫队
---

地球防卫队换肤前先做 UI 清点导出：`ui-workspace/exports/20261104-remaining-ui-01` 一次 13 分钟的运行，产出 7 个界面、14 个状态、99 个资源的截图加节点映射包。这篇讲映射链怎么建——为什么截图必须带 GlobalObjectId 才算设计交接——以及第一版"证据全部进 Git"的政策怎么被 85.8 万行提交逼着改掉。

## 一、拍图容易，交接难

直接让 agent 对着预览截图，产出是一堆 PNG 相册：图上某个按钮对应哪个 prefab 里的哪个节点、用的哪张 SpriteFrame，全都靠人肉对答案。换肤要改几十个界面，答案对不上就翻车。另一个更疼的坑是证据存储：第一版 workspace-contract（`ee83a9f4`，2026-11-04）要求"formal export packages under version control"，大文件用 Git LFS。当时觉得合理——证据不进版本库就没法复核，规则原文写着 "Never leave the only required copy in ignored storage"。实际后果：一次 7 屏的导出提交了 **287 个文件、858,043 行插入**，单个状态的节点映射 `SpeedRunWin.nodes.json` 就有 60,530 行，PNG 二进制没配 LFS 直接进了 Git，仓库 pack 涨到 2.66 GiB。

第二天 `da0fb4f2` 就反转了政策：`ui-workspace` 里只跟踪 workspace.json、README.md 和 registry.json 三个文件，正式产物留在本地 Git-ignored 存储靠路径加 SHA-256 引用；fresh clone 缺证据时报 `local evidence unavailable`，而不是伪造文件。哈希把"可追溯"和"进仓库"解耦了——校验在本地就能做，不需要仓库承载字节。

```
-# Disposable UI workflow intermediates; keep formal exports/designs tracked.
-/ui-workspace/temp/
+# UI workflow: track only configuration, the canonical registry and overview.
+# All other artifacts stay local in place; do not force-add generated evidence.
+/ui-workspace/*
+!/ui-workspace/workspace.json
+!/ui-workspace/README.md
```

## 二、映射链的三段设计

先解决**定位**。`scan_project.py`（213 行）先静态扫 prefab 出候选，再和运行时导航对账（manifest 里 `staticReconciled: true`，跑了 2 轮运行时遍历）；每个节点落成一条可回溯记录，JSON 里连"这个字段是手填的还是程序生成的"都有标记：

```json
{"locator": {"prefab": "assets/Frames/Prefab/PopupOption.prefab",
  "path": "PopupOption[0]/Background[0]", "sourceIndex": 2,
  "fileId": "GlobalObjectId_V1-2-18f85262...-1730242686860875-0",
  "authored": true},
 "runtimeUuid": "Node.9508",
 "ownershipEvidence": "Registered target panel subtree...",
 "rect": [0, 0, 1080, 1920], "resourceIds": [], "renderers": [...]}
```

截图上的像素靠 rect/quad 命中节点，节点靠 locator 指回 prefab 里的精确位置，renderers 再指到源 SpriteFrame——链路每一环都可以拿源工程核对。状态身份处理另一个问题：设置的 ON/OFF 是同一界面的证据，不是两次重绘任务；变化的金币计数器、计时器被排除出状态身份，避免把"数字变了"当成"界面变了"。到不了的状态（BossFail 这类结算画面正常流程触发不了）用隔离 prefab 渲染兜底，但逐个标注 `isolated fallback, not normally reached`，7 个兜底图不冒充运行时覆盖。

coverage.json 本身就写着 `checksPassed: false`、`"Discovery has not demonstrated convergence"`，连 sourceConsistency 一致性检查失败都如实入库。共享资源的分级另有标准：99 个资源里只有 22 个进 `actualShared`，判定标准是运行时证据——同一个 SpriteFrame 被 7 个界面、14 个状态同时消费才记录消费者列表，"长得像"只算候选，不冒充结论。

## 三、成熟参考方案

隔离截图这套，Playwright 的 `toHaveScreenshot` 机制几乎逐条同构：元素级截图隔离单个组件、`mask` 用粉色盒盖住时间戳广告等动态区域（官方明确 mask 不等于 `display:none`——被盖区域仍占布局，布局塌了照样报 diff）、截图要连拍两帧一致才算稳定，基线按 browser-platform 后缀绑定，且更新基线必须人工审过 diff——静默刷基线等于销毁证据。我们排除计数器、标注兜底图这两处做法，对得上 Playwright"mask 是有意的覆盖损失"的定位。

映射链本身，浏览器世界的 Source Map 是更老的同构物：ECMA-426 规范里 `mappings` 字段用 Base64 VLQ 把压缩产物的每个位置编码回 `sources` 里的源文件，DevTools 靠它调试压缩后的代码。nodes.json 让截图可审计，source map 让压缩产物可调试，两者承担同一角色。没有现成先例的部分是"共享资源三级分级"和"状态身份排除计数器"，这是按换肤下游的实际需求做的取舍。遗留问题也明说：`.gitignore` 不追溯已跟踪文件，今天 ui-workspace 下仍有 5857 个历史文件留在库里，2.66 GiB 的 pack 没做 filter-repo 清理。

## 参考

- [Visual comparisons（Playwright Docs）](https://playwright.dev/docs/test-snapshots)
- [PageAssertions.toHaveScreenshot（Playwright API）](https://playwright.dev/docs/api/class-pageassertions)
- [JavaScript Source Maps 简介（Chrome for Developers）](https://developer.chrome.com/blog/sourcemaps)
- [Source map format specification（ECMA-426）](https://ecma-international.org/wp-content/uploads/ECMA-426_1st_edition_december_2024.pdf)
