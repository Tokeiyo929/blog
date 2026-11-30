---
title: 资源迁移先立账本：1612 条 SHA256，基线只增不减
category: "[代码解析]"
date: 2026-11-18
project: 猫骑士（Unity 小游戏）
---

猫骑士从 Laya 迁 Unity 时漏搬了 23 张签到图，签到 UI 迁到一半图不在工程里，只能回 Laya3 历史找回。教训固化成一份账本 `Migration/Input/package-layout.json`，1612 条资源逐条登记 SHA256，基线只增不减——改一张图、挪一次位置都会撞上校验。

## 一、清点漏了 23 张签到图

迁移第一步是清点哪些图要搬。当时的判断依据是引用扫描，FrameRewards 下 img_egg1、img_gold_box、img_mask、img_title_bg 这批签到图没被搬进 Unity——扫描时签到 UI 还没迁移，引用没扫到，看起来就是「没被用到」。等签到 UI 迁过去要图了，工程里没有；Laya 工作区那边这批图也已经被清掉，唯一的原件躺在 Laya3 历史 pin 住的提交里。

`1eaa9d3b`（11-10）把 23 张原图从 Laya3 历史捞了回来，提交说明写明 "Recover the approved original sign artwork"，图片基线从 1486 涨到 1509。这次事故之后清点换了做法，账本逐条登记，谁动过、动成了什么，都要可查。

## 二、账本和四条纪律

清单先行。package-layout.json 顶层 `format: "catknight-packages-v1"`，1612 条资源（png 1451、jpg 16、json 56、mp3 46、wav 43）分属 19 个 bundle，每条五个字段：source（源文件名）、bundle（归属包）、path（Unity 路径）、previous（迁移前旧路径）、sha256（内容哈希）。previous 记迁移前的旧路径，图挪过还能对回去；sha256 是内容哈希，改一个字节就对不上。

校验跟着清单走，`Assets/Editor/TextureImportMigration.cs` 里两条都拦：

```csharp
if (!File.Exists(path) || Hash(path) != (string)row["sha256"])
    throw new InvalidDataException("Image bytes differ from original: " + path);
if (Path.GetFileName(path) != Path.GetFileName((string)row["source"]))
    throw new InvalidDataException("Image name differs from original: " + path);
```

字节对不上清单抛异常，文件名对不上 source 也抛异常。导入设置一并锁死，npotScale=None、mipmap 关、Uncompressed、Sprite 走 Single+FullRect，Unity 默认的 NPOT 缩放和压缩别想碰源图的任何一个像素；`Verify()` 逐张比对尺寸与 GUID，报告落在 `Migration/Evidence/texture-import.json`。GPU 压缩留给构建档位统一决定（详见[纹理压缩选型](post24.html)），导入这层只管源图字节。

基线只增不减，恢复要审批。那 23 张图的准许原文硬编码在代码里，逐字对不上就不放行。

```csharp
if ((string)recovery["approval"] != "恢复这 23 张历史原图，基线改为 1509" ||
    (int)recovery["originalImages"] != 1486 || (int)recovery["totalImages"] != 1509 ||
    approved.Count != 23)
    throw new InvalidDataException("Image inventory differs from the approved recovery");
// Extend the existing GUID baseline only; never regenerate the original 1486 identities.
```

1486 条原始 GUID 一个不许重生成，新增的图必须逐条出现在审批清单里且 sha256 匹配，否则报 "Unapproved image addition or changed GUID"。挪图也是同一套纪律。`14de403d` 把 829 张图按归属包挪位，全部走 AssetDatabase.MoveAsset，字节、完整 .meta、GUID 一个不动，路径变化记进 previous；共享图搬 FrameCommon，Frame 私有贴图被别的包引用直接抛异常。

图集和字体也记在同一本账里。13 个图集装 744 张 sprite，哪些图进图集由 `FrameAtlasMigration.cs` 扫 prefab 决定，RawImage、BitmapNumber 数字长图、材质依赖的 10 张 UV 图保留原图坐标不进图集；全工程唯一字体从 16.4MB 的 NotoSansCJKsc 子集到 825KB，1825 个字符三重 SHA256 对账。

## 三、成熟方案是同一套思路

npm 的 package-lock.json 给每个包登记 `integrity` 字段，官方原话："A sha512 or sha1 Standard Subresource Integrity string for the artifact that was unpacked in this location."——依赖装到哪个目录都锁着字节，装包时校验对不上就拒绝。Cocos 热更新 Manifest 同理，官方手册写「一般推荐用文件的 md5 校验码来作为版本号」，更新时「通过比对每个文件的版本来确定需要更新的文件列表」。猫骑士这份账本是同一个套路：路径做索引，sha256 当锁，更新前逐条比对，只是锁的对象从依赖和下载换成了自家美术资源。

## 心得

「看起来没被引用」不是证据，23 张签到图就是这么丢的。清点完成不等于迁移完成，账本要赶在资源前面建起来，基线只增不减——恢复要审批原文，挪动要记 previous，改动要撞 sha256，再想静悄悄弄丢一张图，就没那么容易了。

## 参考

- [package-lock.json — npm 官方文档](https://docs.npmjs.com/cli/v10/configuring-npm/package-lock-json)：integrity 字段原句，SRI 哈希锁定解包制品
- [热更新手册 — Cocos Creator 2.4 文档](https://docs.cocos.com/creator/2.4/manual/zh/advanced-topics/hot-update.html)：Manifest 以 md5 为版本号、逐文件比对的原文
