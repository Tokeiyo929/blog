---
title: 注水按钮实现
category: gameplay
date: 2026-11-30
project: 地球防卫队
---

《地球防卫队》战斗 HUD 里有三张注水升级卡：280×170 的填充区，进度 = money/50，攒满 50 元整卡注满。这块绿色填充先后用模板缓冲（Mask）和节点缩放（ProgressBar）各救过一次场，11-30 的 `bf378666`「注水按钮」把裁切下沉到 SpriteFrame 的采样窗口，三张卡的 Mask 归零。

## 一、17px 的水，塞不进两个 16px 的盖

最早的注水卡把九宫格图直接交给 ProgressBar 竖向缩放。填充图 `Common_Btn_Round10px_09` 是 64×64 的圆角贴图，四边各留 16px 的盖，描边就画在盖里。缩放动的是整个节点：5 元 = 10% 进度，填充区只剩 17px 高，两个盖 32px 直接穿透节点，四个圆角互相重叠打架；就算进度过半，顶盖也跟着节点顶端走，水线上永远顶着一个圆角。`6425fb0d`「修复基础升级卡片的进度描边」的修法是加 Mask：图保持原尺寸铺满，Mask 从下往上裁出进度部分——圆角永远在原位，水线是刀切的平线，圆角、描边、水线三者全保住。代价是三张卡各挂一个运行时生成的 Mask：每个都在付模板缓冲的钱，还打断合批（上一篇的结论）。11-27 清理 prefab 里 19 个 Mask 时（`7091135`），这三个没进清点——它们是脚本运行时 new 的，不在 prefab 里。

## 二、删 Mask 删出一次回滚

11-27 删 Mask 战役当天，`3b2e4ed0`（17:51）顺手把 SourceSlicedFill 的 Mask 分支也删了：全走 ProgressBar 原生缩放，零 Mask 零开销。两小时后 `f25f4cae`（20:05）git revert 掉这一笔——缩放版的老穿帮原样回来：盖跟着水线走，低进度盖重叠。第一节那次翻车，两天内又演了一遍。

终版 `bf378666`（SourceSlicedFill.ts 106 行重写）的分工是：ProgressBar 继续管节点缩放（原生、无 Mask），裁切下沉一层——不动节点，改纹理的采样窗口。组件持有两份 SpriteFrame：原图不动，克隆一份做裁切：

```ts
private setFrame(sprite: Sprite, frame: SpriteFrame): void {
    this.sourceFrame = frame;
    this.progressFrame = frame.clone();
    this.progressFrame.packable = false;   // rect 每帧在改，不能被动态图集重新打包
    sprite.spriteFrame = this.progressFrame;
}
```

`packable = false` 不是随手加的：Cocos 引擎注释写明这是「Sets whether sprite can be packed into dynamic atlas」，packable 为 true 的帧可能被收进动态图集，rect 一变坐标全错。裁切本体在 `refreshFrameInsets` 里，跟着进度走：

```ts
const progress = bar.progress;
if (progress <= 0 || progress >= 1) {           // 0%/100% 直接用原图
    frame.rect = source.rect;
    frame.insetTop = progress >= 1 ? source.insetTop : 0;  // 顶盖只在满格归还
    frame.insetBottom = source.insetBottom;
} else {                                        // 裁源图最下段做采样窗口
    const cropHeight = Math.max(1, Math.round(source.rect.height * progress));
    const crop = source.rect.clone();
    crop.y = source.rect.y + source.rect.height - cropHeight;
    crop.height = cropHeight;
    frame.rect = crop;
    frame.insetTop = 0;                          // 源码原文：Top cap returns only at full fill, so waterline stays flat.
    frame.insetBottom = Math.min(source.insetBottom, cropHeight);  // 低进度盖塌陷守卫
}
```

三处守卫各有出处。`insetTop = 0` 是源码注释的原文翻译：顶盖只在满格归还，水线才是平的——进度到 100% 时 `insetTop` 才还回原图的 16。`Math.max(1, …)` 防 rect 高度归零；`insetBottom = min(16, cropHeight)` 守低进度，裁出的窗口比盖还薄时 inset 不能超过窗口本身，否则九宫格又穿。节点高度（170×progress）和采样窗口高度（64×progress）按同一个比例走，被拉伸的只有中间的纯色填充区，盖永远原样渲染——描边画在盖里，所以不变形。测试断言也跟着升级——`masked === false`、`money == 50 ? top > 0 : top == 0`、底边对齐误差 `< 0.01`，测 0/5/25/49/50 五档。代价也诚实，每张卡多克隆一份 SpriteFrame 元数据（纹理共享，开销可忽略），性能收益没有单独重测，并进 11-27 删 Mask 那条战线的总账。

## 三、成熟方案也把裁切做在采样层

- Godot 的 `TextureProgressBar` 把两件事做进同一个控件：`nine_patch_stretch = true` 时「Godot treats the bar's textures like in NinePatchRect」，`fill_mode = FILL_BOTTOM_TO_TOP` 时「The texture_progress fills from bottom to top」——裁切在控件内部完成，用户不挂 Mask。
- Unity uGUI 的 `Image.Type.Filled` 文档原句：「A Filled Image will display a section of the Sprite, with the rest of the RectTransform left transparent.」实现也在采样/顶点层：填充时顶点收缩——`v.x = v.z - (v.z - v.x) * m_FillAmount`，`fillAmount` 触发 `SetVerticesDirty` 重建顶点，不碰模板缓冲。
- Cocos 自己的 `ProgressBar` 是缩放派（totalLength + 节点尺寸），没有裁切模式——正是第一节撞的墙；想要「盖不变形 + 水线平」，只能自己把裁切做在 SpriteFrame 上，连带踩掉 packable 的动态图集坑。

## 心得

裁切的成本取决于做在哪一层：模板缓冲最贵（付钱 + 断批），节点缩放会拖动盖，采样窗口免费且盖不动。九宫格要裁切时先问一句：裁的是节点还是采样？竖条的水线交给 `insetTop`，低进度交给 `min`。

这套方案的适用范围是竖条，上线当天就被点破了：17:11 的 `2a6f7eea` 给 `refreshFrameInsets` 加了一行方向护栏——「Waterline cropping is vertical only.」横条的圆帽长在纹理上下两条边，`insetTop = 0` 会把上缘的圆角削成直口，而横条的水线在左右两端本来就近乎平，牺牲圆帽什么也换不来；日常任务横条后来用回 Mask 做矩形采样窗（`b290cb64`），`0f921a81` 再让它跳过克隆帧保住合批。同一份 SourceSlicedFill 里，竖条走采样窗口，横条走 Mask，ProgressBar 缩放是共同的底座——「Mask 没有存在理由」只在竖条上成立，结论要带上适用范围。

## 参考

- [TextureProgressBar — Godot 文档](https://docs.godotengine.org/en/stable/classes/class_textureprogressbar.html)："If true, Godot treats the bar's textures like in NinePatchRect."
- [Image.cs — Unity uGUI](https://github.com/Unity-Technologies/uGUI/blob/master/com.unity.ugui/Runtime/UGUI/UI/Core/Image.cs)："A Filled Image will display a section of the Sprite, with the rest of the RectTransform left transparent."
- [sprite-frame.ts — Cocos Engine](https://github.com/cocos/cocos-engine/blob/master/cocos/2d/assets/sprite-frame.ts)："@en Sets whether sprite can be packed into dynamic atlas."
