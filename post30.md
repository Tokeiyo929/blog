---
title: 删掉的 Mask 又回来了：结论要带上适用范围
category: "[代码解析]"
date: 2026-12-14
project: 最强斗士
---

《最强斗士》注水按钮的填充条，上一篇《裁切做在采样窗口》刚下过结论：把水线交给 `insetTop`，把低进度交给 `min`，Mask 就没有存在的理由。上午 10:54 落库的终版（`bf378666`），当天 17:11 被同仓库的一条横条进度条打脸：同事在同一个函数上加了一行方向护栏；两天后，Mask 换了个形态回到这个文件。这篇写它回来的三步路线，和那句结论缺掉的适用范围。

## 一、横条一进来，结论先穿帮

穿帮点在 `insetTop = 0` 这行上。竖条（注水卡）裁掉顶帽换水线平，是赚的；横条的圆帽长在纹理上下两条边，同一段裁切直接把横条上边缘的圆角削成直口。横条的「水线」在左右两端，本来就平，牺牲圆帽什么也换不来。

17:11 的 `2a6f7eea`（Preserve rounded edges on horizontal progress bars）没给横条补一套横版裁切，只加了一行护栏：

```typescript
// Waterline cropping is vertical only. Horizontal bars need their full nine-sliced texture.
if(!source||!frame||!bar||!t||bar.mode!==ProgressBar.Mode.VERTICAL)return;
```

护栏写在方向上，等于承认采样窗口方案有适用范围：竖条成立，横条不成立。

## 二、Mask 换了个形态回来

12-02 `b290cb64`（Fix daily mission progress bar fill alignment）修日常任务进度条（MissionItem.prefab），新属性 `revealHorizontal`，tooltip 写明动机：「保持填充图与底框同尺寸，按进度裁切，避免压缩圆角。」非竖向且开了它，Mask 回来：

```typescript
if(this.revealHorizontal&&!vertical){
    this.clip=control.addComponent(Mask);
    this.clip.type=Mask.Type.GRAPHICS_RECT;
}
...
private refreshClip():void {
    const view=this.clip.node.getComponent(UITransform)!;
    view.width=this.transform.width*this.progressBar.progress;
}
```

这与 11-27 删掉的那种 Mask 有两点不同：一是图保持原尺寸，Mask 只开一个矩形采样窗，窗口宽度每帧按 `宽 × progress` 收缩；二是它是组件内按方向的 opt-in 属性，模板缓冲和断批的账只付在 MissionItem 这一条横条上，三张注水卡仍走免费的裁切帧。`2a6f7eea` 已经证明横条上保圆帽和裁切帧不可兼得，Mask 是剩下的选项里最省的。

12-03 `0f921a81`（优化 A/B 版增益弹窗合批）补上另一笔账单：克隆帧带 `packable=false`，A/B 弹窗里横向填充被拆出合图批次。新属性 `shareHorizontalFrame`（tooltip：「横向填充直接使用原始图像，允许与同图集的界面元素合批。」）让横条跳过克隆：

```typescript
private setFrame(sprite:Sprite,frame:SpriteFrame,vertical:boolean):void {
    if(!vertical&&this.shareHorizontalFrame){
        sprite.spriteFrame=frame;return;
    }
    this.progressFrame=frame.clone();
    this.progressFrame.packable=false;
```

至此同一个组件里三技术并存：竖条走裁切帧（`insetTop` 管水线平），横条走 Mask 采样窗（帽全保），`shareHorizontalFrame` 管横条合批，ProgressBar 的节点缩放是两者共同的底座。

## 三、成熟方案：方向是参数，不是分支

AOSP 的 ClipDrawable 用一套机制吃两个方向，类注释原句：「A Drawable that clips another Drawable based on this Drawable's current level value … as well as a gravity to control where it is placed in its overall container. Most often used to implement things like progress bars」。`clipOrientation` 取 HORIZONTAL 或 VERTICAL，`gravity` 决定从哪边生长，level 0..10000 驱动裁切量，Android 进度条的填充就是它。

Godot 的 TextureProgressBar 把方向收进控件参数：`fill_mode` 原句「The fill direction. See FillMode for possible values.」，FillMode 枚举 9 档，含 FILL_BOTTOM_TO_TOP 与 FILL_BILINEAR_TOP_AND_BOTTOM；`nine_patch_stretch` 原句「If true, Godot treats the bar's textures like in NinePatchRect」。同一控件、同一套九宫格纹理，方向只是一个枚举值。

两家的答案一致：能改控件，就把方向做成参数，裁切只写一份。Cocos 的 ProgressBar 连裁切模式都没有（上一篇已证它只有节点缩放），控件改不了，只能在组件层按方向分治。分治可以，但护栏和结论都得带上适用范围：那行 VERTICAL-only，就是「Mask 就没有存在的理由」缺掉的半句。

## 参考

- [ClipDrawable（AOSP）](https://github.com/aosp-mirror/platform_frameworks_base/blob/main/graphics/java/android/graphics/drawable/ClipDrawable.java)：clipOrientation 与 gravity 一套机制吃两个方向的原句
- [TextureProgressBar（Godot）](https://docs.godotengine.org/en/stable/classes/class_textureprogressbar.html)：fill_mode 枚举与 nine_patch_stretch 的原句
