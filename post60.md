---
title: UI 换皮原位接入
category: 优化
date: 2026-12-22
project: 兽人
---

《兽人》（Horde Gates）钢金换皮共 121 张贴图、1,951 处引用。新图原位替换，保留 GUID；九切、PPU 收回 Sprite 与 RectTransform，PNG 逐张登记。

## 一、从生图到原位：三次被 bug 逼回来的决定

| 版本 | 当时怎么做 | 当时为什么合理 | 逼着改的 bug |
| --- | --- | --- | --- |
| `306279b5` | 钢金皮肤生成到新目录，注册表 27 个资产、692 行 | 新风格配新文件，原图一根不动 | 引用和动态路径要跟着搬，535 处共享边框的消费者没人敢逐个确认 |
| `e3ce4be1` | 改成原位替换，注册表压到 9 个资产、257 行 | 路径、GUID、fileID 都不动，Prefab 绑定自然活着 | 老切线还留在图里，`cad11100` 只能在 23 个文件里拿 PPUM 找补 |
| `2f7ab8dc` | 83 处 `m_PixelsPerUnitMultiplier: 2.6374998` 归 1，涉及 80 个文件 | 一张圆角图给不同控件用，乘数看起来是最省事的旋钮 | 同一个 Sprite 在宽窄尺寸和重建工具里算出不同圆角，静态改完还会被作者工具写回 |

九切也绕了一圈。`frame.png` 只有 72×72，22 像素边线吃掉 44 像素，中间只剩 28 像素可拉伸；`e6ca59bb` 先把 border 收到 10，`4dad10ab` 再收到 5。这张图在注册表里挂着 535 处引用、43 个消费者，border 一改，这些引用全得跟着重算。

## 二、终版把身份和几何分开管

终版只做原位替换，像素换掉，GUID 和路径不动。`ui-workspace/reskin/registry.json` 里每个 accepted 资产都记着正式路径、GUID、local fileID、真实尺寸、border、PPU 和 consumerCount，做到 121 条、全部 `integration: in-place`。`frame` 这条就是 72×72、border 5、535 处引用：

```json
{
  "assetId": "frame",
  "guid": "62a85c7a98f8ede44b8b701cd5cad237",
  "size": [72, 72],
  "spriteBorder": [5, 5, 5, 5],
  "integration": "in-place",
  "referenceCount": 535,
  "consumerCount": 43
}
```

Sprite 导入 PPU 沿用原值（这张是 100），UI `Image.pixelsPerUnitMultiplier` 固定为 1，显示尺寸只由 RectTransform 的 Width/Height 决定。这条规则写进了 `.codex/skills/unity-ui-reskin/SKILL.md` 和 `references/acceptance.md`，验收时 Prefab 和 Play Mode 都要逐项查，不然下一批又把乘数调回去。

过了注册表还不算完，还得过消费者和整页两关。一张图放进这 43 个消费者里未必都合格；整页不保真，也不等于每张图都要重做。角色、皮肤、装备默认 `retained-original`，`notes/original-image-coverage.tsv` 把 311 张源图逐张登记（195 张 retained、42 张 sequence-frame、59 张 restored-original-file），原图回退算未完成项，不冒充新 UI 已完成。

CI 再把"原始尺寸不许被压缩"钉进代码。`ci/horderush/GameNexusTextureCompression.cs` 把序列帧、UI 和四类图标排除在 maxTextureSize 之外，只让其他纹理走统一压缩：

```csharp
// Preserve the authored dimensions of sequence strips, UI sheets, and collection icons.
pixelAtlases.UnionWith(buildAssets.Where(path =>
    path.StartsWith("Assets/Handoff/Sequence/", StringComparison.Ordinal) ||
    path.StartsWith("Assets/Handoff/UI/", StringComparison.Ordinal) ||
    path.StartsWith("Assets/Handoff/Icon/IconHero/", StringComparison.Ordinal) ||
    path.StartsWith("Assets/Handoff/Icon/IconUnit/", StringComparison.Ordinal) ||
    path.StartsWith("Assets/Handoff/Icon/IconSkill/", StringComparison.Ordinal) ||
    path.StartsWith("Assets/Handoff/Icon/IconTower/", StringComparison.Ordinal)));
int MaxSize(AssetImporter importer) => pixelAtlases.Contains(importer.assetPath)
    ? DefaultSize(importer) : Math.Min(size, DefaultSize(importer));
```

## 三、成熟方案也给的是同一条路

Unity 官方把 Sliced 定义成"用 3×3 精灵分区，调整大小不会扭曲角点，只拉伸中心"，PPU 由 Sprite 导入设置决定并影响 UI 尺寸；`.meta` 文件保存资源的唯一 ID，移动或重命名资源不会破坏引用。Godot 的 `NinePatchRect` 把四边 margin 写成像素值，缩放时只平铺侧边和中心，角落保持不变；Cocos Creator 的 `SpriteFrame` 直接把 `insetLeft/Right/Top/Bottom` 和 `uvSliced` 存在资产里。三家都把几何留在资产里，实例只挑资产和显示尺寸。

Unity 确实留了 `pixelsPerUnitMultiplier` 这个每实例旋钮，我们禁用它是因为这张 `frame` 有 43 个消费者，还有一批 Editor 作者工具会重建场景；把旋钮留在实例上，等于把同一个圆角交给 43 处各自解释。禁用 PPUM 是我们自己的取舍。

## 心得

换皮做到最后，真正稳定下来的是几样东西各放哪里：`.meta` 放身份，Sprite 放切线，RectTransform 放尺寸，注册表放来源。还没做完的有几项：动态路径要改代码才能迁移的缺口仍是 unresolved，真机视觉和指针输入没验，CI 只守住了导入尺寸，不证明运行渲染；生成服务的调用授权也不能从旧项目继承。121 个 accepted 资产、1,951 处引用、510 条消费者记录，是分 27 个批次攒下来的，每批都留了证据。

## 参考

- [可视组件（Unity 2021.3 手册）](https://docs.unity3d.com/cn/2021.3/Manual/UIVisualComponents.html)
- [资源元数据（Unity 6000.0 手册）](https://docs.unity3d.com/cn/6000.0/Manual/AssetMetadata.html)
- [图形和字体 Assets 准备（Unity 6000.0 手册）](https://docs.unity.com/zh-cn/engine/6000.0/manual/best-practice-guides/bpg-uiad-index/graphic-and-font-assets-preparation)
- [NinePatchRect（Godot 4.5 文档）](https://docs.godotengine.org/en/4.5/classes/class_ninepatchrect.html)
- [SpriteFrame（Cocos Creator 3.8 API）](https://docs.cocos.com/creator/3.8/api/en/class/SpriteFrame)
