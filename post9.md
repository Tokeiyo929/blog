---
title: RG美术资源管理标准
category: 代码解析
date: 2025-12-03
project: rungoddness
---

RG美术资源管理标准


本文讨论了 RG 美术资源管理标准，涵盖资源分类、命名、特效、纹理、模型等多方面的规范，以降低管理和维护成本。关键要点包括：
1. 制定目的：科学合理的规范可大幅降低资源管理和维护成本，避免冗余和混乱。
1. 资源分类和目录规范：项目资源主文件夹为 PackageRes，采用驼峰命名法，无空格和特殊字符；首包资源放 PackageRes/LocalResource，后续动态下载资源放 PackageRes/Raw。
1. Assetbundle 命名：LocalResource 文件夹下遵循 local-{project} 规则，Category 文件夹下遵循 {project}-{project}…规则。
1. 粒子特效要求：控制粒子数量和面数，关掉 play on wake，减少材质球；不同类型特效有命名规范；控制粒子系统数量和粒子数，限制贴图大小。
1. 纹理压缩格式：统一做 astc 6*6，无 Alpha 通道和带 Alpha 通道的贴图有不同压缩格式建议。
1. 模型规范：按角色代码命名，材质球与漫反射贴图名称一致，控制三角面数、骨骼数，限制贴图尺寸。
1. 其他规范：用 FR2 工具查看资源引用数量，通用组件复用，控制材质尺寸、图标资源尺寸、粒子特效数量、动画帧数和 UI 图集大小。 

## 一. 制定美术资源管理规范的目的

降低管理和维护成本
科学合理的规范可以大幅度降低资源的管理和维护成本，避免出现资源冗余和混乱的情况。

## 二. 资源的分类和目录规范

1. 项目资源主文件夹PackageRes
1. 所有目录名称和资源名称使用驼峰命名法，每个单词首字母大写，资源路径中不允许出现空格和除下划线以外的其他特殊字符.
1. 需要放置首包中的资源放置在PackageRes/LocalResource文件夹中 ，PackageRes/Raw文件夹下资源为后续动态下载

## PackageRes/LocalResource文件夹放置规则

需要放置首包中的资源放置在PackageRes/LocalResource文件夹中，非必要loading之前的资源不要放置到该         文件夹内

## PackageRes/Raw文件夹放置规则


### 1.PackageRes/Raw/Function文件规则

所有引用文件放到PackageRes/Raw/Function 文件夹内 比如FBX，animtor, effect，spine文件等 这些文件            由美术上传，上传时和程序沟通是否新增文件夹，按具体功能新增子文件分类

### 2.PackageRes/Raw/Category文件规则

所有打AB名的文件放置到该文件夹内，比如：UI图片，预制体，音效，表格等 并且这些文件由程序和UI输出        预制体的美术同事上传，根据不同功能程序新增子文件夹，资源必须有bundle name


## Assetbundle命名


### 1. LocalResource文件夹下Assetbundle名遵循local-{project} 规则，如：local-prefab


### 2. Category文件夹下Assetbundle名遵循{project}-{project}…，例如：                Category\Prefabs\Camera\FogCamera.prefab，命名为prefab-camera


### 3.命名bundle名

1.单独设置名字 单独设置bundle名 
![飞书文档 - 图片](images/img_009_001.png)

2.选中文件夹也可设置文件夹内bundle名 ,这个可具体看下设置的bundle名是否符合，也可程序手动修改下
![飞书文档 - 图片](images/img_009_002.png)
### 4.BundleOrganizeManager 

新增的bundle name 需要程序添加到该代码中

## 三. 粒子特效要求


### 1.基本要求

- 严格控制粒子的数量和面数
- play on wake 一定要关掉
- 粒子的材质球要尽量少 ，增加动态合批的机会
- 大多数情况下不用粒子碰撞，除非特殊效果的特效，并且是比较重要的特效。
- 在制作特效的时候尽量主动思考用什么方式可以达到最佳的利用效率。在做每个特效的时候都要考虑粒子系统，粒子数量，贴图张数，材质数量。

### 2.命名规范

- 公用技能特效：[前缀]_[名称]
- 角色技能类特效：[前缀]_[角色代码]_[动作后缀]
- 角色非技能特效：[前缀]_[角色代码]_[名称]
- 场景特效：[前缀]_[场景名]_[名词]
- UI特效：[前缀]_[名称]
说明:
- [前缀]：fx_ui 等
- [角色代码]：通常为1位字母和多位数字，如C001, M001
- [动作后缀]：atk、atk2、atk3、ult
- [名称]：代表特效的名称、类型、或行为的英文命名，如：fire、light、sleep、open等
- 角色技能特效前缀必须为fx_skill,非技能特效不能使用fx_skill前缀，每个角色身上同名技能特效只能存在一个。

### 3.粒子数与Particle System

一个粒子系统大概是24kb，所以请尽量用比较少的粒子系统来创建出合适的效果
Prefab里面的粒子系统无用的或者临时的部分提交前删除掉，否则会增加文件大小
一个特效最多不要超过五个不同材质的粒子系统，能少尽量少用。
同样也尽量减少使用材质。材质，粒子系统都会增加drawcall数量，将直接影响性能。
每个粒子系统最多控制在15个左右的粒子数，保持合理利用

### 4.贴图规范

- 贴图大小限制在128x128
- 请尽量使用灰度贴图，通过粒子系统控制颜色
- 强化资源复用，严格限制同类效果贴图的数量

## 四. 纹理压缩格式


### 1.纹理格式统一做astc


### 纹理格式统一做astc 6*6 暂时


### 2.无Alpha通道的贴图

无Alpha通道的贴图建议压缩格式为ASTC 8x8。如果贴图为法线贴图，建议压缩格式为ASTC 5x5。有更高要求的贴图（比如面部、场景地面），可以设置压缩格式为ASTC 6x6，法线贴图为ASTC 4x4 资源资源名后缀加_n。

### 3.带Alpha通道

有Alpha通道的贴图建议压缩格式为ASTC 5x5。有更高要求的贴图（比如特效、UI），可以设置压缩格式为ASTC 4x4。

## 五. 模型

- 模型文件按角色代码进行命名
其他详见：RG_UI规范    RG美术资源管理标准
- 材质球名称与漫反射贴图名称应保持一致
- 角色三角面数怪物1000-3000  ，英雄5000-7000
- 角色骨骼数建议限制在90，极限值不可超过90，尽量少
- 每个角色应只尽量包含一个网格对象。
- 贴图尺寸不允许大于1024。战斗内的可以尽量小 如128 , 256, 512

## 四. 其他


### 1.FR2工具可查看当前资源引用数量 


### 2.按钮，tog,道具，底框通用组件等尽量做通用组件复用

装备子物体：Category/Prefabs/UI/Cell/EquipmentItemCell
技能子物体：Category/Prefabs/UI/Cell/SkillItemCell
头像子物体：Category/Prefabs/UI/Cell/UIAvatarCell
背包子物体：Category/Prefabs/UI/Cell/UIBagItemCell
通用按钮：Category/Prefabs/UI/Common/CommonBtn
通用资源条：Category/Prefabs/UI/Common/UIMoneyCell

### 3.材质的尺寸

- 除特殊资源，材质尺寸不允许大于1024。
- 图标资源必须是32*32 64*64 128*128 256*256 512*512之一。
- 材质球用到的资源尺寸必须是正方形且尺寸满足2的N次幂。
- 帧动画的尺寸根据使用场景严格控制大小。
- 粒子特效资源粒子数量必须小于100
- 单个动画帧数控制在20以内
- UI图集最大限制 4096

---
