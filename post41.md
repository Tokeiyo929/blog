---
title: UI 合批与动态图集耗尽
category: 代码解析
date: 2026-12-22
project: 地球防卫队
---

《地球防卫队》12 月做 UI 抓帧，12 个高消耗页面五轮 drawcall 均值 46.08~62.25。12-16 一天内三笔提交：`a7679f78` 根因修复、`cc80d875` 运行时兜底、`3d8314e4` 又删掉兜底。三次改动的共同线索是动态图集被耗尽。

## 一、图集用满之后，合批断在哪

Cocos 的动态图集在运行时把小贴图拼进大图集来合批，引擎默认上限 5 张 2048×2048。`e34d4ccd`（11-26）把 BITMAP 模式 Label 的文字光栅化结果也插进图集，当时看是免费收益——文字和 sprite 就能并进同一个 drawcall。但官方文档对 BITMAP 的警告写在明处：「由于动态合图会占用更多内存，该模式只能用于文本不常更新的 Label」。我们的高频数字每变一次就重光栅化一次，旧字形在图集里留洞；引导面板的隐藏按钮随层级切换整块重光栅化；297×512 的启动大图一插进图集就占掉一整块。五张用满后，新贴图挤不进去，原有小贴图退回独立纹理，合批链整段断掉——任务页 126、图鉴 79 个 drawcall 的账就是这么来的。

## 二、根因修复、运行时兜底、删掉兜底

`a7679f78`（12-16）修根因三处：高频数字 Label 改 CHAR 模式，字形进全局共享的字符图集，不再占动态图集；`Load.ts` 拦截 `insertSpriteFrame`，大图不进动态图集；引导面板隐藏节点保持原层级，避免切换触发重光栅化。守门那段代码：

```ts
manager.insertSpriteFrame=function(frame){
    // Large standalone frames leave little room for small UI labels.
    // Check the frame, so small HUD sprites sharing a sheet still batch.
    const rect=frame.rect;
    if(rect && rect.width*rect.height > 256*128)return null;
    return insert.call(this,frame);
};
```

剩下的拆批来自渲染顺序交错——相邻 drawcall 能合并的前提是渲染顺序相邻。`cc80d875` 当晚写 146 行 `UIBatchOrder` 每帧重排渲染器，图集用满时在切页前重置，顶点缓冲从 144 KiB 扩到 768 KiB，均值压到 20.25；代价是 872 个渲染器的排序中位耗时 1.45 ms，外加切页重置的纹理上传。当晚 `3d8314e4` 又删掉全部兜底，改预制体分层加静态图集：12 页均值 43.83，比排序版多 23.58，但逐帧排序和图集重置归零；皮肤角标从 10 张共 34,448 字节收到 1 张 1,589 字节。中途还测过扩大 CHAR 范围，均值 39.25，可字符图集写入位置从 720 涨到 949、按钮文字变细，为保留字重没合入。

## 三、官方文档里的同一套账

`a7679f78` 的三处修复，每一处都在文档里有对应句。CHAR 模式：「Label 将以“字”为单位将文本缓存到全局共享的位图中……能支持文本的频繁修改，对性能和内存最友好」；「同样启用 CHAR 模式的多个 Label 在渲染顺序不被打断的情况下仍然能合并 Draw Call」——兜底版逐帧排序，就是在人工维持这个「不被打断」；静态分层则把顺序写进预制体，不再需要人守。动态图集文档：「默认只有贴图宽高都小于 512 的贴图才可以进入到动态合图系统」，我们收紧到 256×128，是自定的更紧预算。重置这条路也有先例：TextMesh Pro 的字体图集按需补字形（源码里的 `TryAddCharacters`），官方文档提供 Clear Dynamic Data，作用是「clears the character and glyph tables as well as the font asset's atlas texture which is also resized back to size zero」——把字形表和图集纹理一并清回零尺寸。和我们切页前调 `manager.reset()` 是同一个动作，只是 TMP 做成编辑器菜单按需点，我们做成切页钩子自动跑。

## 心得

合批不是打开某个开关，而是一套预算纪律：文字走共享字形图集、大图守门、绘制顺序写进预制体。动态图集是全 UI 共享的预算，谁都能花，坏了却一起赔。运行时兜底（逐帧排序、图集重置）是把结构问题转嫁给每帧的 CPU；预制体分层把成本一次性付清，剩下的 43.83 是结构本身的底价。

## 参考

- [Label 组件参考（Cocos Creator 3.8 手册）](https://docs.cocos.com/creator/3.8/manual/zh/ui-system/components/editor/label.html)：BITMAP 与 CHAR 缓存模式的机制原句
- [动态图集（Cocos Creator 3.8 手册）](https://docs.cocos.com/creator/3.8/manual/zh/advanced-topics/dynamic-atlas.html)：贴图大小限制与启用控制
- [渲染组件合批说明（Cocos Creator 3.8 手册）](https://docs.cocos.com/creator/3.8/manual/zh/ui-system/components/engine/ui-batch.html)：Mask、Graphics 无法与其他组件合批
- [Font Assets（TextMesh Pro 4.0 文档）](https://docs.unity3d.com/Packages/com.unity.textmeshpro@4.0/manual/FontAssets.html)：Clear Dynamic Data 重置图集的原句
