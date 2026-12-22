---
title: 音频分包瘦身
category: "[代码解析]"
date: 2026-12-22
project: 猫骑士
---

猫骑士（Laya 迁 Cocos）的第一版迁移把音频原样搬进主包：89 个文件 8,585,341 字节，42 个 WAV 从未被播放过。引用审计加一轮测试抓包后，终态是 27 个 MP3 共 993,162 字节，装进了微信和抖音的独立分包（`0bdfbc2`、`02fda78`、`3631121`）。

## 一、源项目的音频遗产全在主包里

Laya 源项目的音频目录里，每个音效同时存着 MP3 和 WAV 两份，`wav/` 目录 42 个文件占 7,072,694 字节；`bootstrap/media/` 里还躺着一份装备音效拷贝。而 `GameAudio.ts` 的别名表全部指向 `mp3/名字`——WAV 从来没被引用过，只是跟着工程一起活到了迁移日。

2026-11-09 的第一版迁移（`eb85ba4`）把这坨东西原样搬进 Root Bundle 的 `assets/Root/sound`。当时的理由站得住：迁移铁律是 UUID 不动、结构原样，先把 2,500 个资源跑通再谈优化。但账算下来吓人——89 个音频文件 8,585,341 字节全压在主包里，而微信小游戏主包红线是 4M（官方原话："整个小游戏所有主包+分包大小不超过 30M，主包不超过 4M"）。光音频一项就是主包预算的两倍，这版结构连微信上传的资格都没有。

## 二、删 61 个文件，bundle 标记分三步补齐

11-10 的第二版（`0bdfbc2`）先做引用审计：别名表只认 MP3，于是 42 个 WAV、2 个 bootstrap 拷贝、17 个无引用 MP3（aoligei、chongya、daibiaoyueliang 这类同为 7,280 字节的占位文件）一次清掉，89 → 28。目录同时从 `assets/Root/sound` 平铺到 `assets/sound`，加载配置改成独立 bundle：

```ts
// 别名表把 27 个名字映射到 bundle 根路径，原名和 .mp3 后缀两种调用都兼容。
SoundHelper.configureSource("sound", "", aliases,
    ["stageBGM", "click", "attack", "attack_3", "hero_death", "jinruguanqia",
        "heal", "levelup", "getcoins", "PickUpEquips",
        "wushuangbo", "tuci_1", "tuci_2", "tuci_3", "jianzhu_up"]);
```

第一个参数从 `Root` 换成了独立的 `sound`，目录参数留空，因为 27 个文件全平铺在 bundle 根上；第二组列表是进游戏后预载的 15 个常用音效。这一版的坑在同一提交里自己撞自己：`audio.test.js` 断言 meta 必须 `isBundle: true`，同提交的 `sound.meta` 里写的却是 `false`——目录挪了、代码改了，把文件夹标成 Bundle 这件事漏了。全量隔离测试 271 项里它红成唯一，一路红到 `02fda78` 补上 `isBundle: true`、`3631121` 再补 `bundleName` 和两平台分包压缩才转绿。分包决策最后落进 `assets/sound.meta`，构建时 Cocos 照它生成微信 `game.json` 的 subpackages：

```json
{
  "isBundle": true,
  "bundleName": "sound",
  "priority": 1,
  "compressionType": { "wechatgame": "subpackage", "bytedance": "subpackage" }
}
```

守卫不只盯配置。`audio.test.js`（359 条断言）把死规矩全写成断言，MP3 必须是 27 个、全部平铺在一个目录、`assets/Root/sound` 不许复活、每个别名解析出的文件必须在磁盘上真实存在；运行时行为也钉进了同一份测试，迟到回调不发声、静音和切后台不累积音效、同名战斗音效并发上限 6。加载侧 `SoundHelper` 进游戏后才预载 15 个常用音效，BGM 等首次触摸解锁才播（微信音频要等用户交互）。主城玩法删除后，`af5b30e` 又把 homeBGM 连别名带文件一起摘掉，终态 27 个 MP3、993,162 字节，比第一版少了 88.4%。

```js
// audio.test.js：把分包决策固化成后来者一定会撞上的墙
equal(audioFiles.length, 27);
equal(bundleMeta.isBundle, true); equal(bundleMeta.bundleName, "sound");
for (const platform of ["wechatgame", "bytedance"]) equal(bundleMeta.compressionType[platform], "subpackage");
for (const [file] of loads) {
    equal(fs.existsSync(path.join(soundRoot, file + ".mp3")), true);
}
```

## 三、成熟方案给的是同一套机制

微信官方分包文档把规则写死了：主包不超过 4M，整包不超过 30M，普通分包不限制大小，用 `game.json` 的 `subpackages` 字段声明。Cocos Creator 自 2.4 起把 Asset Bundle 做成官方分包通道：文件夹勾 Is Bundle、压缩类型选小游戏分包，构建时自动把配置写进 `game.json`、产物落进发布包的 `subpackages/` 目录——我们 meta 里那两行 `wechatgame`/`bytedance` 配置走的就是这条官方路径，没有自造轮子。顺带说一句，WAV 本身并不违规：微信上传白名单里 wav 是合法后缀，删掉 7MB WAV 不是平台不支持，是引用审计判它死重。说穿了，分包就是按需下载：先删死重再分包，顺序反过来，省下的只是搬运次数。

## 心得

这两轮留下两条顺序：先审计引用再动资源，89 个文件里 61 个的死活一测便知；配置类改动（isBundle、bundleName、subpackage）让测试先写好预期，meta 慢一步都会当场红。`0bdfbc2` 那条红了两天的测试就是钉在墙上的规矩。微信和抖音的真机分包加载目前只验到构建产物和配置，仍是遗留观察项。

## 参考

- [分包加载 - 微信小游戏官方文档](https://developers.weixin.qq.com/minigame/dev/guide/base-ability/subPackage/useSubPackage.html)：主包 4M、整包 30M 限制与 subpackages 配置
- [代码包 - 微信小游戏官方文档](https://developers.weixin.qq.com/minigame/dev/guide/base-ability/code-package.html)：上传文件白名单（含 wav/mp3）
- [小游戏分包 - Cocos Creator 2.4 文档](https://docs.cocos.com/creator/2.4/manual/zh/editor/publish/subpackage.html)：Is Bundle + 小游戏分包压缩类型自动生成 game.json
