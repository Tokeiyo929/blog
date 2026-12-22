# 技术博客

静态站点，公开地址为 [tokeiyo929.github.io/blog/](https://tokeiyo929.github.io/blog/)。浏览器读取同目录下的 Markdown，部署时无需 Node.js 或构建服务。

## 本地预览

在仓库根目录运行 `python run_server.py`，访问 [本地首页](http://127.0.0.1:8000/) 或 [模拟 Pages 子路径](http://127.0.0.1:8000/blog/)。直接双击 HTML 时浏览器会限制模块和 Markdown 请求。预览服务会为不存在的页面返回站点的 404 页面。若更改部署子路径，同步调整 `404.html` 的 `base` 和 `run_server.py` 的路径映射。

首页按立项月份倒序展示产品。顶部「产品目录」可跳转到对应卡片。产品名 `name` 和可选的 `aliases` 需全局唯一，用来匹配文章的 `project`。匹配不到的文章列在「其他手记」。产品配置不可用时首页仍展示全部手记，重试只补载失败的配置。

从相关手记打开文章时，网址的 `product` 参数限定上下篇范围，返回时定位到对应手记。直接打开文章或从 RSS 阅读时，按全站文章顺序翻页。已下线的归档搜索参数 `q` 不再参与导航。旧版 `products.html#post-N` 链接会保留锚点并跳转到首页。

点击产品截图可放大，左右键或单指横划翻页，Esc 关闭。平台标签沿用 `平台:状态` 格式，例如 `googleplay:1` 表示已上架，`googleplay:0` 表示计划上架。

文章顶部的阅读导航随页面滚动保持可见。展开目录可以查看当前章节、跳到其他标题或回到顶部，按 Esc 收起。使用浏览器后退会恢复离开时的阅读位置。

## 文章管理

建议使用 Python 3.11 或更高版本。本地预览只需标准库；发布需要 markdown 包（`python -m pip install markdown`），用于把 Markdown 转成 RSS 全文订阅的 HTML 正文。

| 操作 | 命令 |
| --- | --- |
| 交互菜单，含删除文章 | `python create_post.py` |
| 导入新稿 | `python create_post.py draft.md` |
| 更新指定编号的文章 | `python create_post.py post33.md` |
| 检查文章和文件状态 | `python create_post.py --list` |
| 同步目录并重新生成所有页面 | `python create_post.py --rebuild` |

- 只改正文时刷新文章页即可看到改动。如果修改了开头的订阅摘要、标题、日期、分类、项目、封面或模板，运行 `--rebuild`。发布、删除和重建都会同步更新 `rss.xml`。交互菜单也会列出 `drafts/` 下的稿件。
- 文章沿用三类标签，`gameplay` 表示玩法实现，`优化` 表示性能和资源优化，`sdk` 表示平台接入。保留 `postN.md` 文件名即可改标题。导入其他同名稿件会先询问是否覆盖。
- 新稿可在开头的两行 `---` 之间填写单行字段 `title`、`date`（YYYY-MM-DD）、`category`、`project`、`cover_image`。已填写字段优先于目录。未填写时沿用现有目录，新稿默认使用开头的一级标题或文件名、当天日期和首张图片。
- `posts-config.json` 保存文章列表元数据（编号、标题、日期、分类、项目、封面）。站内跳转按编号在当前目录解析，兼容本地和子路径部署。保留该文件的备份，旧文章的项目和分类可能只保存在目录中。
- 修改 `products.json` 的 `name`、`title` 或 `aliases` 后运行 `--rebuild`，同步文章目录中的 `projects` 索引。产品介绍可直接修改。
- 图集的 `src` 指向原图，`width`、`height` 填原图尺寸。大图可加 `preview` 指向同目录的独立 WebP 文件。首次运行 `python -m pip install Pillow`，新增或替换这类截图后在仓库根目录执行 `python -m publishing.gallery`，一起提交图片和配置。普通预览和发文无需 Pillow。
- 删除文章会记录已删除的最大编号 `last_id`，新稿自动编号时跳过这些旧地址。手工指定 `postN.md` 仍会使用该编号。
- 重建会检查缺失正文、重复编号和日期格式。校验失败时先修复报错，避免手工删除目录记录。部署时一并提交 Markdown、生成的 HTML、目录和引用的图片。
- 可将 `BLOG_PUSH_SCRIPT` 设为本机 Node.js 同步脚本路径。单篇发布或菜单同步后会运行它，默认关闭。命令行 `--rebuild` 只生成本地文件。

## 代码结构

| 文件 | 职责 |
| --- | --- |
| `index.html`、`assets/js/products.js`、`assets/js/gallery.js` | 首页产品、相关手记和截图预览 |
| `assets/js/catalog.js`、`assets/js/list-navigation.js` | 目录校验、产品分组、上下篇范围和列表定位 |
| `assets/js/section-nav.js` | 首页产品目录与文章目录共用的锚点、焦点和键盘操作 |
| `assets/css/` | 公共样式 site.css 和各页面样式 |
| `templates/post.html`、`create_post.py` | 文章模板与生成工具，避免逐篇手改 HTML |
| `publishing/` | 文件写入、RSS 与站点地图生成和可选的产品预览图生成 |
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

第二条命令只需在首次运行浏览器测试前执行。测试默认使用已安装的 Chrome，可设置环境变量 `BLOG_BROWSER=msedge` 改用 Edge。在临时本地端口和独立浏览器环境中以 `/blog/` 子路径运行，拦截外部请求并模拟 Gist。覆盖文章生成、模板一致性、移动和桌面布局、章节跳转、产品图集、加载重试、代码复制和重叠批注。

## 实现参考

- [PhotoSwipe 手势](https://github.com/dimsemenov/PhotoSwipe/blob/v5.4.4/src/js/gestures/drag-handler.js) 和 [键盘操作](https://github.com/dimsemenov/PhotoSwipe/blob/v5.4.4/src/js/keyboard.js) 的切图与焦点恢复。本站用原生对话框和指针事件实现。
- [Pelican 订阅生成](https://github.com/getpelican/pelican/blob/4.11.0/pelican/writers.py) 将文章数据和订阅输出分离的做法。全文订阅走 RSS content 模块的 content:encoded（RSS_FEED_SUMMARY=False），Markdown 转 HTML 后正文直接进条目。
- [Pelican 站点地图插件](https://github.com/pelican-plugins/sitemap) 的 XML 站点地图输出：首页加文章页各占一个 url，lastmod 取文章日期。
- [AstroPaper 文章布局](https://github.com/satnaing/astro-paper/blob/v5.5.0/src/layouts/Layout.astro) 每篇文章输出 canonical、og:url、og:image 和 twitter:card 组，meta 标签集中在同一布局里。
- [VitePress 路由](https://github.com/vuejs/vitepress/blob/v1.6.4/src/client/app/router.ts) 的键盘操作与滚动位置恢复。
- [VitePress 章节目录](https://github.com/vuejs/vitepress/blob/v1.6.4/src/client/theme-default/components/VPLocalNavOutlineDropdown.vue) 的目录开关、外部点击关闭和回到顶部。
- [VueUse useStorage](https://github.com/vueuse/vueuse/blob/v13.9.0/packages/core/useStorage/index.ts) 的跨标签页存储事件过滤和错误处理。
- [Prism Autoloader](https://github.com/PrismJS/prism/blob/v1.30.0/plugins/autoloader/prism-autoloader.js) 的语言别名和依赖处理。
- [mark.js](https://github.com/julkue/mark.js/blob/8.11.1/src/lib/mark.js) 的跨文本节点范围计算。
- [github-slugger](https://github.com/Flet/github-slugger/blob/2.0.0/index.js) 的重复标题编号策略。本站保留中文字符，优先使用正文中显式指定的 ID。
- [a11y-dialog](https://github.com/KittyGiraudel/a11y-dialog/blob/main/src/a11y-dialog.ts) 的对话框焦点恢复和 Esc 退出行为。本站通过浏览器原生 `dialog` 实现。
- [github-markdown-css](https://github.com/sindresorhus/github-markdown-css/blob/v5.8.1/github-markdown.css) 的图片、表格与代码溢出处理。

## 许可证

MIT License
