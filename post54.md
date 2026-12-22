---
title: Excel 配表导出器实现
category: 优化
date: 2026-12-22
project: 厨房大逃亡
---

《厨房大逃亡》12-08 新增 `com.tangbing.config-tables`（`98b9f95cd`）：386 行 C# 将 14 张 Excel 表导出为 4671 条运行时 JSON 记录。

## 一、17 位小数逼出了一套自写解析器

恢复工程的运行时直接吃 JSON 数组：`ReaOriginalBusinessData.cs` 用 `ReaAssetLoader.Load<TextAsset>("StaticData/Group/" + name)` 取文本，再套一层 `{"rows": ...}` 交给 `JsonUtility.FromJson`。Excel 沿用 TowerCar 的六行表头，`A1` 是 `导出文件`、`B1` 是目标文件名，第 4 行填导出范围（`c`/`cs`/`sc`/`s`），第 5 行类型，第 6 行字段名，第 7 行起是数据，A 列含 `#` 或 `*` 的行跳过。换现成配表工具就得同时改表头和运行时读取点，成本不划算。

自写的主因是精度。14 个导出 JSON 里共有 1583 个浮点数，32 个超过 15 位有效数字，`GuardianData.AtkSpeed` 独占 13 个，原值像 `1.2000000476837158`。`XlsxWorkbook.cs` 对普通数值单元格统一按 `number.ToString("G15")` 读，因为 Excel 保存数值时会带二进制舍入尾数；如果 AtkSpeed 也存成数值单元格，就会变成 `1.20000004768372`，校验器每次都判「待更新」，导出器每次重写整个文件，连带 Unity 重导入。当时的处理是把 AtkSpeed 在 Excel 里以文本保存（实测 `Sheet8` 的 `F9` 单元格 `t="str"`、值 `1.2000000476837158`），导出时按原文输出：

```csharp
case FieldType.Number:
    string number = value.Trim();
    var match = NumberCell.Match(number);
    if (!match.Success || !double.TryParse(number, NumberStyles.Float, Invariant, out double parsed) ||
        double.IsInfinity(parsed))
        throw new FormatException("应填写有限数字（支持小数及科学计数法）。");
    // Write the source digits directly so Excel text cells can carry full precision.
    return new JRaw(IsFloat(match) ? number : number + ".0");
```

`JRaw` 保住了写入端，比较端还要防 Newtonsoft 把数字解析成 double 后丢精度：`Matches` 先调 `NormalizeJsonNumbers`，把每个数字转成「符号 + 有效数字 + 十进制指数」的字符串，再做 `JToken.DeepEquals`。OOXML 转义也得单独处理：`excel/StaticData.xlsx` 里有 201 个单元格含 `_x000D_`（回车），`DecodeText` 用正则 `_x([0-9a-fA-F]{4})_` 还原，否则多语言台词里的换行会原样变成字面量。公式错误或有 `<f>` 无缓存结果的单元格直接抛带「文件名 / sheet名」的 `InvalidDataException`。

## 二、只写变化的表，落盘不留半截文件

`98b9f95cd` 把导出器放进 `Packages/com.tangbing.config-tables` 嵌入式包：`ConfigTableExport.cs` 260 行、`XlsxWorkbook.cs` 126 行，加包描述共 465 行，唯一依赖是 Unity 已带的 `com.unity.nuget.newtonsoft-json` 3.2.1。读 xlsx 没引第三方库，只用 BCL 的 `ZipArchive` + `XDocument` 解析 `xl/workbook.xml`、`xl/_rels/workbook.xml.rels`、`xl/sharedStrings.xml` 和 sheet XML；`File.Open` 带 `FileShare.ReadWrite | FileShare.Delete`，Excel 开着时也能读，跳过 `~$` 锁文件并在 `.gitignore` 里补了 `/excel/~$*.xlsx`。

两个菜单 `Tools/配置表/校验 Excel` 与 `导出 Excel 到 JSON` 共用 `Run(write)`，命令行走 `-executeMethod Tangbing.ConfigTables.ConfigTableExport.ExportAll`。任何一张表的 A1/B1、导出范围、字段类型、重复字段名或 B 列记录标识出错，都在写盘前抛异常。通过校验后只重写 `Matches` 判为不同的表，写盘用临时文件加 `File.Replace`：

```csharp
string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
using (var stream = new StreamWriter(temporary, false, new UTF8Encoding(false)) { NewLine = "\n" })
using (var writer = new JsonTextWriter(stream) { Formatting = Formatting.Indented })
    rows.WriteTo(writer);
if (File.Exists(path)) File.Replace(temporary, path, null);
else File.Move(temporary, path);
```

按这套规则复刻解析 `excel/StaticData.xlsx`（549081 字节）的 14 张表、4671 条记录、96 个字段，13 张表与 `Assets/StaticData/Group/*.json` 语义完全一致；只有 `TransText` 第 314 行的 5 个语言单元格不同（Excel 里是「制作糖饼 / Make Hotteok」，JSON 里是「制作牛丸 / Make Beef Balls」）。这正好是 `校验 Excel` 会报出的待更新项，`WriteJson` 也只会重写这一个文件。

## 三、Luban 的列标记与 .NET xlsx 库的取舍

Luban 的 Excel 约定和这套六行表头几乎同构：`##group` 行用 `c`/`s`/`cs` 区分客户端与服务器列、留空表示各端都导；`##` 注释行整行不导出；`bool` 接受 `true`/`false`/`0`/`1`/`是`/`否`；它还提供 Excel2TextDiff 把表格转成文本以便进 git diff。我们的第 4 行 `c`/`cs`/`sc`/`s`、A 列 `#`/`*` 和布尔值解析是同一套思路的裁剪版。没直接上 Luban，是因为它要靠 `luban.conf` 和 schema 生成目标代码，而这里的运行时 `JsonUtility` 已经把 JSON 数组结构定死，换工具得连读取点一起改。

读 xlsx 的成熟库也有现成的：ExcelDataReader 的 `ExcelReaderFactory.CreateOpenXmlReader` 走的就是 ZIP + OpenXml，支持 .NET Framework 4.6.2 与 .NET Standard 2.0；EPPlus 用 `ExcelPackage` 读写，但自 v5 起采用 PolyForm Noncommercial License 1.0.0，商业用途需另购许可。我们只处理自家这一种表头，用 BCL 读 4 类 XML part 就能把依赖压到 Unity 自带的单个包。代价也认：只支持 xlsx、表头行号写死在 1/4/5/6、没有跨表外键校验，命令行导出入口还没接进仓库 CI。

## 心得

`JRaw` 留原串，`NormalizeJsonNumbers` 统一比较，17 位小数不再被当成每次都要重导的脏数据。

## 参考

- [Excel 基础表头约定（Luban / datable.cn）](https://www.datable.cn/docs/excel/basics)：`##group` 列标记、注释行与 bool 取值
- [groups 与多端导出（Luban / datable.cn）](https://www.datable.cn/docs/concepts/groups-targets)：client/server 分组导出机制
- [ExcelDataReader（GitHub）](https://github.com/ExcelDataReader/ExcelDataReader)：`CreateOpenXmlReader` 与 OpenXml 支持格式
- [EPPlus License（GitHub）](https://github.com/EPPlusSoftware/EPPlus/blob/develop/license.md)：PolyForm Noncommercial License 1.0.0
- [Newtonsoft Json for Unity（Unity 文档）](https://docs.unity3d.com/Packages/com.unity.nuget.newtonsoft-json@3.2/manual/index.html)：`com.unity.nuget.newtonsoft-json` 3.2.1
- 项目内：`tangbing_u3d/README.md` Excel 配置表章节、`Packages/com.tangbing.config-tables/Editor/`
