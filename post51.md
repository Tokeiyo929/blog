---
title: Resources 移除与 Frame 包重组
category: "[代码解析]"
date: 2026-12-22
project: 厨房大逃亡
---

《厨房大逃亡》（tangbing_u3d）11-23 清空 Resources，703 个文件重排成 9 个 Frame* 包（`af0728d23`），改用 `ReaAssetLoader` 按包键加载。

## 一、旧目录的账算不清，第一版校验还失灵了

从 APK 恢复出来的工程把资源堆在 `Assets/Resources`、`Assets/Frame`、`Assets/Common`、`Assets/Sprite`，音频、配置表、字体、图集都按字符串路径从 `Resources.Load` 取，散落在运行时脚本和几十个编辑器检查脚本里。小游戏要按包加载，Resources 里不管有没有引用都会被一起打进玩家包，启动序列化也要为全部对象建索引。

目录先搬了，校验器还在按旧路径判断。`28b6a1283` 把 `ResourceLayoutValidator.cs` 的旧路径判断改成 `path.StartsWith("Assets/")` 打头——AssetDatabase 返回的每条路径都以它开头，于是**所有资源都被判成遗留路径**；更要命的是 `ValidateMenu` 当时只做 `Debug.Log(Validate().ToString())`，校验失败也不会拦住构建。搬完 715 个文件后，校验器把每条路径都报成遗留，等于没校验。11-24 `844bf4d6d` 才把它修对：遍历 `AssetDatabase.GetAllAssetPaths()`，用第二段目录名匹配 `LegacyRootFolders`，再按类型补一条「AudioClip 必须落在 `Assets/Sound/`」的规则，并让校验失败直接抛 `InvalidOperationException`。

中间还试过把 43 个 SRDebugger 文件从嵌套目录拍平到一层（`64bb7e459`），下一笔提交 `4bd20c300` 整个回退了。这笔回滚没留原因，最后的选择是按 Frame* 归属保留目录层级，不为了图省事动第三方资源结构。

## 二、按归属分包，一套键在编辑器和包里都能查

终版目录写死在 `Assets/Architecture/README.md`：`Load` 放入口场景，`Root` 放玩法场景与组合根，`Frames/Frame*/Prefab|Texture|Atlas` 按界面功能各占一包，`Sound`、`StaticData/Group`、`Icon`、`Guide` 各管一类。`0d82adaa0` 挪动的 132 个文件是 0 增删的纯移动，保住 Unity GUID；`e8eb0a4e3` 把 UI 图收进各 Frame 的 13 张 spriteatlas。

加载口收在一个 94 行的 `ReaAssetLoader`（`Assets/Root/Script/Core/Bridge/ReaAssetLoader.cs`）。编辑器里按同一组键查 AssetDatabase，玩家里查已注册的 AssetBundle，检查脚本和运行时代码不再各写一套路径：

```csharp
#if UNITY_EDITOR
        var path = FindEditorPath(key, type);
        return string.IsNullOrEmpty(path) ? null : AssetDatabase.LoadAssetAtPath<T>(path);
#else
        foreach (var bundle in RuntimeBundles.Values)
        {
            var asset = bundle.LoadAsset<T>("Assets/" + key) ?? bundle.LoadAsset<T>(key);
            if (asset != null) return asset;
        }
        return null;
#endif
```

建包交给 `PackageBuild.cs`：按归属目录打成 `root`、`framecommon`、各 `frame*`、`sound`、`staticdata`、`icon`、`guide`，用 `ChunkBasedCompression`，输出 `catalog.json`。按目录统一扫最省事，但 `AddDirectory` 把 `MainScene.unity` 一并扫进了 `root` 包，Title 没法从 catalog 单独载入玩法场景；`372470f11` 把它单拆成 `rootscene` 包并在目录扫描里排除 `.unity`；`9db84ce1d` 让 Title 在 `REA_BUNDLED_PLAYER` 下先等 `ReaStartupPackages.Load` 读完 catalog、载完包，再按 `RootScene` 切场景，不再硬编码 `"MainScene"`。

CI 现在直接拦住缺目录或残留 Resources 的提交。`ci/tests/test-package-layout.ps1` 先由 `8cfbf0763` 建起，检查 10 个必需目录和 Frame* 子目录，再由 `bc850f63b` 加上递归禁 Resources：

```powershell
$resourceFolders = @(Get-ChildItem $assets -Recurse -Directory | Where-Object { $_.Name -eq 'Resources' })
if ($resourceFolders.Count -ne 0) { throw "Resources folders remain $($resourceFolders[0].FullName)" }
```

## 三、Addressables 与 Cocos Asset Bundle 的同构解法

Unity 官方文档把 Resources 的问题说得很直白："Assets in Resources folders are always included in the Player build, even if they're not referenced by anything. This can lead to large build sizes."并且构建时会把它们合成一个序列化文件，"similar to building one large AssetBundle"。Addressables 用 Group 决定哪些资产打成同一个 AssetBundle，Content catalog 负责「map your assets to the resources that contain them」。我们的 `PackageBuild.cs` 加 `catalog.json` 就是这两件事的手工版本，只是没有引用计数和按需下载。

Cocos Creator 3.8 的 Asset Bundle 走的是同一条目录即包的路子：官方文档写明「自定义 Asset Bundle 是以文件夹为单位进行配置的」，包内「所有资源的配置信息包括路径、类型、版本信息都会被合并成一个 `config.json` 文件」，启动时 `assetManager.loadBundle` 只载清单，再 `bundle.load` 取资源；场景走 `bundle.loadScene`。文档还专门要求共享资源放在高优先级包里避免复制多份，对应我们固定出来的 `FrameCommon`。

没上 Addressables，是因为这是恢复工程，原脚本、GUID 与编辑器检查脚本都要保住，引入新包会连带改一批依赖。代价是 `ReaStartupPackages` 启动时全量拉完 catalog 里的包，没有按场景懒加载，也没有增量更新。

## 心得

搬文件本身不费事，费事的是改完路径后怎么确认没漏改。校验器第一版全量误报、又只打日志，那批移动全靠人工复查；`844bf4d6d` 改成按目录分段判断并在失败时抛异常，才算有了拦截。真机包出来再补一组体积和启动耗时对照。

## 参考

- [Introduction to the Resources system（Unity 官方文档）](https://docs.unity.com/en-us/engine/6000.7/manual/assets-and-media/assets-managing-runtime/assets-resources-system/loading-resourcesat-runtime)：Resources 全量入包、单序列化文件与启动索引开销
- [Addressables overview（Unity Addressables 文档）](https://docs.unity3d.com/Packages/com.unity.addressables@1.21/manual/AddressableAssetsOverview.html)：Group 分包与 Content catalogs 机制
- [Asset Bundle 介绍（Cocos Creator 3.8 文档）](https://raw.githubusercontent.com/cocos/cocos-docs/master/versions/3.8/zh/asset/bundle.md)：按文件夹配置 Bundle、config.json 清单与 loadBundle/loadScene
- 项目内：`Assets/Architecture/README.md` 归属约定、`ci/tests/test-package-layout.ps1` 目录闸机
