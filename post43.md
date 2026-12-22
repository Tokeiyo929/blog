---
title: IL2CPP APK 的静态还原流水线
category: 代码解析
date: 2026-12-22
project: Wonder Drill
---

还原安卓游戏 Wonder Drill（`com.abstratum.drill` 1.0.0，Unity 6000.0.78f1 的 IL2CPP 构建）时，C# 全部编成了 ARM64 机器码，玩法证据只能从 APK 里抠。我们用 10 个脚本共 795 行的静态流水线，把 1,245 个方法入口、105 份玩法配置、21 段 GLES3 着色器程序从二进制里还原出来——终版数据能逐字节接续原版玩家的存档。

## 一、无符号代码、序列化资产、编译后的 shader

`libil2cpp.so` 加上 `global-metadata.dat`，跑 Il2CppDumper 就能拿到 `dump.cs` 和 `script.json`——社区标准第一步，结果却不能直接用。`dump.cs` 混着几十个程序集的类型，游戏自己的代码只散在其中三个（Assembly-CSharp、firstpass、Drill.Ground）；`script.json` 给了每个方法的名字和 RVA，**没给函数边界**。直接对 `libil2cpp.so` 开 Ghidra 自动分析更糟：ARM64 的尾调用用 `b` 代替 `bl`，反编译器当成普通跳转，函数边界切错；二进制里还有三个抛异常不返回的运行库入口（RVA 0x2103688/0x2103690/0x2103698），错误推断顺着一串调用链扩散。

资产侧同样卡住。AssetRipper 能导出 3 个场景和 38 个 Prefab，但 shader 是默认的 Dummy 模式——材质全部灰掉，导出的 `.shader` 只剩属性和占位渲染代码，地层和迷雾的真实渲染逻辑编译进了着色器二进制。

## 二、四层还原：元数据、代码、资产、shader

流水线按依赖顺序铺四层。**元数据层**先用 `analyze_dump.py` 解析 `dump.cs` 头部的 Image 表（`// Image N: name.dll - typeStart`），按 TypeDefIndex 区间把三个游戏程序集的全文切出来；`index_native.py` 再从 script.json 的 ScriptMethod 建 RVA 有序表——**函数边界就用相邻方法入口**，IL2CPP 的方法在代码段里连续排布，下一个入口就是上界。同名符号按 RVA 归并，`Drill.` 前缀筛出 1,245 个玩法入口。

**代码层**是 Ghidra 导出脚本 `WonderDrillExport.java`：按索引逐个建函数，尾调用按「无条件跳转 + 目标是已知方法入口」识别后改成 CALL_RETURN 流覆盖，三个异常入口显式标记不返回：

```java
// These build-specific ARM64 shims all raise exceptions without returning to the caller.
for (long rva : new long[]{0x2103688L, 0x2103690L, 0x2103698L}) {
    Function exceptionShim = getFunctionAt(base.add(rva));
    if (exceptionShim != null) exceptionShim.setNoReturn(true);
}
```

反编译并行化用 ThreadLocal 给每个 worker 发独立 DecompInterface（它不是线程安全的），单函数 12 秒超时。1,245 个入口全部反编译成功，配套 capstone 逐指令导出 ARM64 清单和直接调用边表。

**资产层**不进 Unity 编辑器——AssetRipper 的导出是文本 YAML，`index_assets.py` 用正则切文档、CSafeLoader 解析，先建 1,022 条 GUID→路径索引，再抽出 `Drill/` 命名空间下的 105 份 MonoBehaviour 配置；场景层级靠递归回溯 `m_Father` 引用重建，Intro 10 个对象、Drill 146 个对象全部落进 TSV。**shader 层**绕开 AssetRipper 直接进 Unity 的 compressedBlob：解 LZ4 段、按平台 ID 9（GLES3）过滤，段内探测 `#version` 头再解出 GLSL 文本：

```python
entry_count = struct.unpack_from("<I", segment)[0]
for entry in range(entry_count):
    start, size, segment_index = struct.unpack_from("<III", segment, 4 + 12 * entry)
    payload = segment[start:start + size]
    if b"#version" not in payload:
        continue
    program = ShaderSubProgram(EndianBinaryReader(payload, endian="<"))
    glsl = bytes(program.m_ProgramCode).rstrip(b"\0")
```

9 个游戏着色器共恢复 21 段可读程序。正确性用两个硬校验收口：从这批配置烘焙出的 Copper Sands 底图，与雷电模拟器实拍的原版底图**哈希一致**；用还原数据写出的存档，原版能接续着继续挖。配置里错任何一个字段，这两条都会断。

## 三、成熟工具链补上的最后一环

**Il2CppDumper 官方就把自己定位成分析器喂料器**：README 明确输出 script.json 给 IDA/Ghidra/Binary Ninja 的脚本导入符号——按它 README 给的用法，导入符号后在 dump.cs 里按关键词搜几个关键方法人工分析；我们要的是整个玩法层重写成可执行 C#，所以把它没做的部分补齐：RVA 边界、全量批量反编译、逐入口状态表。**AssetRipper 官方承认 shader 反编译的局限**（Dummy Shaders 是默认且最稳的模式）——既然导出物只剩占位，就回到运行时数据块里解。全量产物带 SHA-256 和断言门，`python scripts/verify_handoff.py` 一条命令可重放核对——这是交接包，另一件事。

## 心得

逆向的瓶颈在边界信息：函数边界取自相邻方法入口，shader 得去 AssetRipper 导不出来的 compressedBlob 里找。判断还原对错要靠原版实测锚——底图哈希和存档接续都可复算，是两条能落地的验收线。

## 参考

- [Perfare/Il2CppDumper（GitHub）](https://github.com/Perfare/Il2CppDumper)：script.json / DummyDll 输出与 IDA/Ghidra/Binary Ninja 脚本生成机制
- [AssetRipper（GitHub）](https://github.com/AssetRipper/AssetRipper)：shader 导出模式与 Dummy Shaders 局限
- [Ghidra](https://ghidra-sre.org/)：反编译器 API 与脚本扩展（DecompInterface / FlowOverride）
