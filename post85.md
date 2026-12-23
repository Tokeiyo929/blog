---
title: 多语言文案对账：catalog 手补、三漏一修与出包前后双门禁
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队换过主角，旧主角的文案没跟着清干净。12-16 `a3ea9e96` 之前，`Localize.json` 里 `Cat_Moving` 这一条下，日文早就是「アヒルが移動中…」，韩文、英文、中文还停在「비버 이동중..」「Beaver is moving..」「海狸正在移动……」——同一条文案四个语言，三漏一修。这次修复同时把「文案该和什么对账」固化成了发包门禁，而门禁要回答的三个问题，得从两轮更早的补齐说起。

## 一、两轮 catalog 答不上的问题

四语言化从 11-11 `ce4be786`「complete Chinese English Korean and Japanese localization」铺开，88 个文件 ±2 万行。做法是 catalog 驱动：人工把 cn/en/ko/ja 四元组整理进 `google-localization.catalog.json`，脚本按 key 灌进 `Localize.json`。效率没问题——问题在 catalog 是一次性产物，没有约定下一次 UI 迭代产生的新文案归谁管。

11-13 `75dc296f`「complete four-language localization for updated UI」又来一轮，这次连条目都带着漂移现场：

```text
["Cat_InCombat","鸭鸭正在保卫星球","Ducks are defending the planet",…]
```

key 叫 `Cat_InCombat`，文案已经是鸭——这一条同时说明两件事：内部 key（跟着资源名走）不必换皮重命名，可见文案必须全量翻新。这轮的补齐方式还是 catalog，外加一个 `byChinese` 中文反查 map（拿中文原文反推 key）和 `hosts` 白名单（哪些类的字符串允许被扫）——两份约定只存在代码注释和当时的人脑里。一个月后的 12-09 `dfecd8db`「fit localized auto-upgrade entry captions」修的是另一类症状：本地化文案撑爆布局，`_enableWrapText` 从 true 改成 false，prefab 缩排迁就文案。

三个提交各修各的：第一轮灌表、第二轮补漏、第三个救布局。而「新 UI 的文案必须进表」「四个语言必须同步」「打出来的包必须来自这份源」这三个对账关系，没有任何一处被写下来——全靠下次有人碰巧发现。

## 二、把对账关系写进检查

`a3ea9e96` 把这些关系写成一份 200 行的检查（`tools/check-legacy-theme-text.py`），形状是对账中心加四路互验。`main()`（`:178`）先读 `Localize.json` 建立合法集合：

```text
expected = check_table(data['mDataList'], 'Localize.json')
if not expected or data['mFirstKey'] != list(expected):
    errors.append('Invalid runtime mFirstKey index')
```

`check_table`（`:39`）逐行查空 key、重复 key、四语言（`LANGS`，`:15`）缺译。然后以 `expected` 为基准，四处各验一次：xlsx 源表直解（`check_excel`，`ZipFile` 解 sharedStrings 和 sheet XML，key 集合与逐字段 diff，不一致报 `differs from runtime`）；prefab 的 `keyLocalize` 绑定缺失（报 `missing binding`）；ts 脚本字符串字面量（`check_script`，`:105`，跳过注释行、把 `\uXXXX` 转义解包后再查——`ビーバー` 藏成 `'\u30d3\u30fc\u30d0\u30fc'` 也逃不掉）；出包后解 APK/AAB 找 Localize 表（`check_package`，`:160`，连表都找不到直接报 `no readable Localize table found`），包内 `mFirstKey` 顺序还要和源表逐位一致。

门禁挂在 Android 发包链上：打包前 `ci/platforms/android/build.ps1:4` 调 `tools/check-theme.ps1` 挂源级检查，出包后 `ci/platforms/android/tools/verify.ps1:10` 带 `-PackagePath` 挂包级检查。两道闸分别夹住「改了源忘了同步」和「包里装的不是这份源」两种漂移。测试（`tests/legacy-theme-text.py:29`）构造假 zip 验证三件事：包里没表必须失败、文案匹配才通过、残留 `Beaver` 必须失败——用例里的 key 就是 `Cat_Moving`，和漂移现场同源。

## 三、成熟参考方案

「对账写进门禁」在翻译生态里各有祖师爷，两边一个管编译期、一个管运行期。

GNU gettext 的 `msgfmt` 文档把编译期检查写成标准动作：「Perform all the checks implied by --check-format, --check-header, --check-domain.」更狠的是 fuzzy 机制：未经人工确认的翻译被标 fuzzy，默认不进编译产物，文档对强行放行的警告是「Note that using this option is usually wrong, because fuzzy messages are exactly those which have not been validated by a human translator」——「这份翻译确认过了吗」这个对账关系，直接决定能不能出包。本仓库没有 fuzzy 标记，但四语言缺译即报错、包表找不到即失败，是同一个思路的硬闸版本。

i18next 把对账放在运行时：`Translator.js` 解析不到 key 时发事件，源码 `:346` 是 `this.emit('missingKey', l, namespace, k, res)`；开 `saveMissing` 后缺失 key 会送进 `missingKeyHandler`（`:332`：`if (this.options.missingKeyHandler) { this.options.missingKeyHandler(l, namespace, k, ...)`）——缺失不再是静默回退，而是可编程的上报事件。catalog 时代的漏网正是静默回退：没有对账机制，谁也不知道哪条文案缺着，直到玩家在海狸版界面里见到一只鸭。

回头看这条链：`ce4be786` 的 catalog 没有错在「人工」，错在把对账关系留在人脑；`75dc296f` 没有错在「又补一轮」，错在补完不说清边界；`dfecd8db` 没有错在「关换行」，错在只救布局不问文案。`a3ea9e96` 固化的不是一份检查，是三个本该有答案的问题：新文案进不进表，四语言同不同步，包和源一不一致。

参考：GNU gettext 手册 [msgfmt Invocation](https://www.gnu.org/software/gettext/manual/html_node/msgfmt-Invocation.html)、i18next 源码 [Translator.js](https://github.com/i18next/i18next/blob/master/src/Translator.js)。
