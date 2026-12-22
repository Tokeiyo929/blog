# 技术博客

静态站点，公开地址为 [tokeiyo929.github.io/blog/](https://tokeiyo929.github.io/blog/)。浏览器读取同目录下的 Markdown，部署时无需 Node.js 或构建服务。

## 本地预览

在仓库根目录运行 `python run_server.py`，访问 [本地首页](http://127.0.0.1:8000/)。直接双击 HTML 时浏览器会限制模块和 Markdown 请求。

首页可按标题、项目、分类或日期搜索，用空格组合多个关键词，例如 `地球防卫队 2026`。上下方向键移动焦点，回车打开文章，Esc 清空搜索。搜索词保存在网址的 `q` 参数中，上一篇和下一篇遵循当前结果的日期倒序，同日文章使用目录顺序。返回列表会定位到刚才阅读的卡片。

产品页读取 `products.json`，按 `name` 和可选的 `aliases` 匹配文章的 `project`，产品名和别名需全局唯一。从相关手记打开文章时，网址的 `product` 参数限定上下篇范围，返回时定位到对应手记。点击产品截图可放大，左右键翻页，Esc 关闭。

文章顶部的阅读导航随页面滚动保持可见。展开目录可以查看当前章节、跳到其他标题或回到顶部，按 Esc 收起。使用浏览器后退会恢复离开时的阅读位置。

## 文章管理

建议使用 Python 3.11 或更高版本。日常发布和预览只需标准库。

| 操作 | 命令 |
| --- | --- |
| 交互菜单，含删除文章 | `python create_post.py` |
| 导入新稿 | `python create_post.py draft.md` |
| 更新指定编号的文章 | `python create_post.py post33.md` |
| 检查文章和文件状态 | `python create_post.py --list` |
| 同步目录并重新生成所有页面 | `python create_post.py --rebuild` |
| 同时为本地封面生成 WebP 缩略图 | `python create_post.py --thumbnails` |

- 只改正文时刷新文章页即可。修改标题、日期、分类、项目、封面或模板后需要重新生成。保留 `postN.md` 文件名即可改标题。导入其他同名稿件会先询问是否覆盖。
- 新稿可在开头的两行 `---` 之间填写单行字段 `title`、`date`（YYYY-MM-DD）、`category`、`project`、`cover_image`。已填写字段优先于目录。未填写时沿用现有目录，新稿默认使用开头的一级标题或文件名、当天日期和首张图片。
- `posts-config.json` 保存公开绝对链接和列表元数据。站内跳转按编号在当前目录解析，兼容本地和子路径部署。保留该文件的备份，旧文章的项目和分类可能只保存在目录中。
- 修改 `products.json` 的 `name`、`title` 或 `aliases` 后运行 `--rebuild`，同步文章目录中的 `projects` 索引。首页和文章页用它匹配展示名、内部名称和别名，保留原有 `project` 字段。只改产品截图或介绍可以直接刷新。
- 删除文章会记录已删除的最大编号 `last_id`，新稿自动编号时跳过这些旧地址。手工指定 `postN.md` 仍会使用该编号。
- 生成缩略图前运行一次 `python -m pip install Pillow`。文件放在 `assets/thumbs/`，按原图内容命名，动图只取首帧。替换原图后执行 `--rebuild` 会停止使用旧缩略图，执行 `--thumbnails` 生成新图。缺少缩略图时首页回退到原图。正文始终使用原图。
- 重建会检查缺失正文、重复编号和日期格式。校验失败时先修复报错，避免手工删除目录记录。部署时一并提交 Markdown、生成的 HTML、目录和引用的图片。
- 可将 `BLOG_PUSH_SCRIPT` 设为本机 Node.js 同步脚本路径。单篇发布或菜单同步后会运行它，默认关闭。命令行 `--rebuild` 只生成本地文件。

## 代码结构

| 文件 | 职责 |
| --- | --- |
| `index.html`、`assets/js/home.js` | 首页卡片和搜索 |
| `products.html`、`assets/js/products.js`、`assets/js/gallery.js` | 产品、相关手记和截图预览 |
| `assets/js/catalog.js`、`assets/js/list-navigation.js` | 目录校验、筛选、上下篇范围和列表定位 |
| `assets/css/` | 公共样式 site.css 和各页面样式 |
| `templates/post.html`、`create_post.py` | 文章模板与生成工具，避免逐篇手改 HTML |
| `assets/js/post.js`、`assets/js/reading.js` | Markdown 渲染和清理、章节目录、锚点与阅读位置 |
| `assets/js/code.js` | 代码复制和 Prism 语言按需加载 |
| `assets/js/annotate.js`、`annotation-ranges.js`、`annotation-store.js` | 依次处理批注交互、文本范围、存储和可选同步 |
| `vendor/` | 本地 Marked、DOMPurify、Prism |

选中正文可添加批注，Ctrl 或 Command 加 Enter 保存，点击高亮查看或删除。默认数据只保存在当前浏览器的 localStorage 中。原有 Gist 同步仅供已配置的设备使用，凭据保存在本机，不要在共享设备启用或提交凭据。Gist 地址变动时需同时调整模板的连接策略，再重建页面。

## 回归检查

```sh
python -m unittest discover -s tests -v
python -m pip install playwright
python tests/browser_checks.py -v
```

第二条命令只需在首次运行浏览器测试前执行。测试默认使用已安装的 Chrome，可设置环境变量 `BLOG_BROWSER=msedge` 改用 Edge。在临时本地端口和独立浏览器环境中以 `/blog/` 子路径运行，拦截外部请求并模拟 Gist。覆盖文章生成、模板一致性、移动和桌面布局、输入法、历史导航、章节跳转、产品图集、加载重试、代码复制和重叠批注。

## 实现参考

- [PaperMod 搜索](https://github.com/adityatelange/hugo-PaperMod/blob/master/assets/js/fastsearch.js) 和 [VitePress 路由](https://github.com/vuejs/vitepress/blob/v1.6.4/src/client/app/router.ts) 的键盘操作与滚动位置恢复。
- [VitePress 章节目录](https://github.com/vuejs/vitepress/blob/v1.6.4/src/client/theme-default/components/VPLocalNavOutlineDropdown.vue) 的目录开关、外部点击关闭和回到顶部。
- [MiniSearch](https://github.com/lucaong/minisearch/blob/v7.1.2/src/MiniSearch.ts) 对索引和查询使用一致的词项处理。本站仅使用浏览器内置的字符规范化和子串匹配。
- [VueUse useStorage](https://github.com/vueuse/vueuse/blob/v13.9.0/packages/core/useStorage/index.ts) 的跨标签页存储事件过滤和错误处理。
- [Prism Autoloader](https://github.com/PrismJS/prism/blob/v1.30.0/plugins/autoloader/prism-autoloader.js) 的语言别名和依赖处理。
- [mark.js](https://github.com/julkue/mark.js/blob/8.11.1/src/lib/mark.js) 的跨文本节点范围计算。
- [github-slugger](https://github.com/Flet/github-slugger/blob/2.0.0/index.js) 的重复标题编号策略。本站保留中文字符，优先使用正文中显式指定的 ID。
- [a11y-dialog](https://github.com/KittyGiraudel/a11y-dialog/blob/main/src/a11y-dialog.ts) 的对话框焦点恢复和 Esc 退出行为。本站通过浏览器原生 `dialog` 实现。
- [github-markdown-css](https://github.com/sindresorhus/github-markdown-css/blob/v5.8.1/github-markdown.css) 的图片、表格与代码溢出处理。

## 许可证

MIT License
