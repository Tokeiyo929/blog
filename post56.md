---
title: UI 换皮映射审计与三图审查
category: "[代码解析]"
date: 2026-12-22
project: 厨房大逃亡
---

《厨房大逃亡》换皮 9 天，306 次生成调用换来 495 张新源纹理。我们把 390 项 UI 元素挂上原图映射，给 57 页 250 个状态建原图、设计稿、实机三图审查，把断链挡在提交前。

## 一、换皮之后构建照过，画面却悄悄错了

恢复工程的 UI 贴图散在 `Resources`、`Frame`、`Common`、`Sprite` 各处，运行时还有两处按名字找图：`Dialog.GetBg` 在场景序列化的 `bg` 数组里 `Array.Find`，找不到就回退 `bg[0]`；`DialogList.json` 62 行里 19 行的 `Thm_Gxxx` 工程内根本没有同名 Sprite，运行时统一落到 `Thm_Unknown`。当时这么写是合理的——恢复工程只求原版表现跑起来，名字匹配加兜底比逐个改绑定省事。可一旦换皮同时改了文件名和目录，这套兜底就把断链吞了：编译过、构建过、只有画面不对。

12-01 `87dab89a2` 撞上了同一类问题。字体从 `Root/Texture/Font/Source/NotoFull.otf` 搬到 `Root/Texture/Font/NotoFull.otf`，5 个 C# 文件里的路径字符串和 `ci/tests/test-package-layout.ps1` 的字体目录断言全失效；`ReaAssetLoader.Load<Font>` 返回 null 后，`ReaHudBinder` 只把 `FontSource` 记成 `"none"` 继续跑。那次提交一趟修了 7 处路径，并把 CI 断言从 `Root\Texture\Font\Source` 改到 `Root\Texture\Font`。12-02 `511bce269` 更隐蔽：`Mat_Cash.mat` 的 `_MainTex` 还指着已去重删掉的旧 GUID，翡翠奖励粒子贴图丢失，是三图审查里 `reward-display/jade` 这一格露出来的，改指 `a4b6d6ab...` 才收住。

代价也摆在明面上：`Design/OriginalUI/SpritePairs/manifest.json` 里 390 项对照有 20 项缺新版、211 项只有原图；`Design/Review/coverage.json` 的 250 个状态里至今 29 个 `pending`，208 组原图与实机同尺寸、24 组不同。

## 二、用像素哈希建映射，用三图对照验实机

11-28 起 `c56af060c`、`640713bb4`、`88eaa54f2`、`6ddfa81d1`、`a2becb967`、`ea5c24ae7` 一步步把「哪张新图替了哪张老图」写成清单。`manifest.json` 以 `baseline: 1ee923b4...` 锚定基线，覆盖 543 个原项目图、370 组配对；每行带 `oldPixelSha256`、`mappingReason`（141 项 `baseline-sprite-atlas-crop`、39 项 `same-ui-slot-new-character`）和 `consumers`，能直接查到是哪个 prefab、anim 或场景在用。`edgeResidual` 只筛透明边缘残留候选，347 项非零，README 写明不能代替人工确认有意描边。同期的 `resource-dedupe.json` 按解码像素 SHA256 把 28 个重复原图纹理收敛到 `Assets/Frames/FrameCommon/Texture`，58 对规范化；`atlas-inventory.json` 移除 16 个逆向生成的 SpriteAtlas，移除前 GUID 引用数为 0，Sprite `.asset` 保留 `m_SpriteAtlas: {fileID: 0}`。

代码侧的兜底也补成了显式匹配，12-02 `e6f127fd9` 改 `Dialog.GetBg` 时先认 `_N` 后缀，再回退旧名，最后才回退 `bg[0]`：

```csharp
private Sprite GetBg(string name)
{
    if (bg == null || bg.Length == 0) return null;
    var newName = name + "_N";
    return System.Array.Find(bg, sprite => sprite != null && sprite.name == newName)
        ?? System.Array.Find(bg, sprite => sprite != null && sprite.name == name)
        ?? bg[0];
}
```

页面级证据是 11-26 `a786dd78f` 建的三图审查画廊：`Design/review-pages.json` 登记 57 页 250 个状态，`coverage.json` 为每格记下 original、design、runtime 三列的 path、sha256、dimensions、signature 与 pending，画廊支持「只看待补与待复验」。第三列不是随手截的图：`ReaSceneEvidenceCapture.cs` 注释写明 `CaptureScreenshot` 在该批处理设置里不出文件，改为 GPU camera-stack 渲染到临时 RenderTexture，临时把 `ScreenSpaceOverlay` Canvas 切到 `ScreenSpaceCamera` 挂 `UI Camera`，`finally` 恢复相机与 Canvas 设置且不保存场景；`CaptureCurrentScreen` 还要求宽高严格等于 `Screen.width/height`，并禁止在严格模式下改 `Camera.aspect`，因为它的 setter 会把自动视口宽高比变成持久 override。

换皮与构建的交界处同样被这个证据链逼出过一个 bug：`1a7d7153a` 把 `FrameAtlasBuilder.cs` 的 `AssetDatabase.Refresh()` 改成 `AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport)`，注释记着延迟导入让上一轮导入任务占着 `.meta` 文件，紧接着的纹理压缩调 `SaveAndReimport` 会让批处理构建报 `Cannot open file ... .meta`。

## 三、Skia Gold 与 Unity 图形测试框架的同构处

Skia Gold 给 Chromium、Skia 管像素回归，用图片像素内容的 hash digest 当唯一标识，`goldctl` 拿新图的 digest 查已批准列表：命中即通过，未命中就上传并判失败，等人在网页上把 digest 标成 positive 或 negative；未裁定的叫 untriaged，同一个测试还允许多个 positive digest 来容忍抗锯齿噪声。我们的 `coverage.json` 用 sha256、dimensions、signature 和 pending 锁住三列对应关系，思路同构，差别是裁定发生在本地画廊，29 个 pending 还没接成 CI 硬闸机。

Unity 的 Graphics Test Framework 则解释了尺寸守卫为什么必须严格：`ImageAssert.AreEqual` 把渲染结果与 known good 参考图比对，`ImageComparisonSettings` 的 `TargetWidth`、`TargetHeight` 与参考图尺寸不符直接判失败，捕获分辨率要靠 `GameViewSize.SetGameViewSize` 固定，像素容差另由 `PerPixelCorrectnessThreshold` 等参数控制。我们没给 250 个状态接自动断言，而是把分辨率和哈希先记进清单，让审查时的「这张图能不能比」有据可查。

## 心得

元素对照的生成与复验命令记在 `Design/OriginalUI/SpritePairs/README.md` 和 `Design/README.md`，提交批次前跑 `python Design/review.py --check`；`edgeResidual` 候选与 29 个 pending 状态仍要人工过目。

## 参考

- [Skia Gold Help（Skia Infra）](https://skia-infra-gold.skia.org/help)：digest 唯一标识、positive/negative triage 与 untriaged 语义
- [Skia Gold（Skia 源码文档）](https://skia.googlesource.com/skia/+/cc3d2d25c58e7e6d0b1fb9e5a7b8b4da670af06e/site/docs/dev/testing/skiagold.md)：基线管理与人工裁定流程
- [About the Graphics Test Framework（Unity 文档）](https://docs.unity3d.com/Packages/com.unity.testframework.graphics@7.2)：`ImageAssert.AreEqual` 与参考图管理
- [Class ImageComparisonSettings（Unity 文档）](https://docs.unity3d.com/Packages/com.unity.testframework.graphics@7.8/api/UnityEngine.TestTools.Graphics.ImageComparisonSettings.html)：`TargetWidth`/`TargetHeight` 尺寸不符即失败与像素阈值
- [Customize tests（Unity 文档）](https://docs.unity3d.com/Packages/com.unity.testframework.graphics@9.0/manual/build-customization/customize-a-test.html)：`GameViewSize.SetGameViewSize` 固定捕获分辨率
- 项目内：`Design/README.md`、`Design/OriginalUI/SpritePairs/README.md`、`Design/OriginalUI/SpritePairs/manifest.json`、`Design/OriginalUI/resource-dedupe.json`、`Design/OriginalUI/atlas-inventory.json`、`Design/Review/coverage.json`、`Assets/Editor/ReaSceneEvidenceCapture.cs`
