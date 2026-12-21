# 技术博客

静态站点，公开地址为 [tokeiyo929.github.io/blog/](https://tokeiyo929.github.io/blog/)。浏览器读取同目录下的 Markdown，部署时无需 Node.js 或构建服务。

## 本地预览

在仓库根目录运行 `python run_server.py`，访问 [本地首页](http://127.0.0.1:8000/)。直接双击 HTML 时浏览器会限制模块和 Markdown 请求。

首页可按标题、项目、分类或日期搜索。上下方向键移动焦点，回车打开文章，Esc 清空搜索。搜索词保存在网址的 `q` 参数中，上一篇和下一篇遵循当前搜索结果的日期倒序，同日文章使用目录顺序。返回列表会定位到刚才阅读的卡片。

## 文章管理

建议使用 Python 3.11 或更高版本。站点和发布工具只需标准库。

| 操作 | 命令 |
| --- | --- |
| 交互菜单，含删除文章 | `python create_post.py` |
| 导入新稿 | `python create_post.py draft.md` |
| 更新指定编号的文章 | `python create_post.py post33.md` |
| 检查文章和文件状态 | `python create_post.py --list` |
| 同步目录并重新生成所有页面 | `python create_post.py --rebuild` |

- 只改正文时刷新文章页即可。修改标题、日期、分类、项目、封面或模板后需要重新生成。保留 `postN.md` 文件名即可改标题。导入其他同名稿件会先询问是否覆盖。
- 新稿可在开头的两行 `---` 之间填写单行字段 `title`、`date`（YYYY-MM-DD）、`category`、`project`、`cover_image`。已填写字段优先于目录。未填写时沿用现有目录，新稿默认使用开头的一级标题或文件名、当天日期和首张图片。
- `posts-config.json` 保存公开绝对链接和列表元数据。站内跳转按编号在当前目录解析，兼容本地和子路径部署。保留该文件的备份，旧文章的项目和分类可能只保存在目录中。
- 重建会检查缺失正文、重复编号和日期格式。校验失败时先修复报错，避免手工删除目录记录。部署时一并提交 Markdown、生成的 HTML、目录和引用的图片。
- 可将 `BLOG_PUSH_SCRIPT` 设为本机 Node.js 同步脚本路径。单篇发布或菜单同步后会运行它，默认关闭。命令行 `--rebuild` 只生成本地文件。

## 代码结构

| 文件 | 职责 |
| --- | --- |
| `index.html`、`home.js`、`home.css` | 首页卡片、搜索、返回定位 |
| `catalog.js`、`site.css` | 共享列表逻辑和基础样式 |
| `templates/post.html`、`create_post.py` | 文章模板与生成工具，避免逐篇手改 HTML |
| `post.js`、`post.css` | Markdown 渲染、清理、阅读时间、上下篇导航 |
| `code.js` | 代码复制和 Prism 语言按需加载 |
| `annotate.js`、`annotation-store.js` | 选区标记、批注存储和可选同步 |
| `vendor/` | 本地 Marked、DOMPurify、Prism |

选中正文可添加批注，Ctrl 或 Command 加 Enter 保存，点击高亮查看或删除。默认数据只保存在当前浏览器的 localStorage 中。原有 Gist 同步仅供已配置的设备使用，凭据保存在本机，不要在共享设备启用或提交凭据。Gist 地址变动时需同时调整模板的连接策略，再重建页面。

## 回归检查

```sh
python -m unittest discover -s tests -v
python -m pip install playwright
python tests/browser_checks.py -v
```

第二条命令只需在首次运行浏览器测试前执行。测试使用已安装的 Chrome、临时本地端口和独立浏览器环境，拦截外部请求并模拟 Gist。覆盖文章生成、模板一致性、移动和桌面布局、搜索导航、加载重试、代码复制和批注。

## 实现参考

- [PaperMod 搜索](https://github.com/adityatelange/hugo-PaperMod/blob/master/assets/js/fastsearch.js) 和 [VitePress 路由](https://github.com/vuejs/vitepress/blob/v1.6.4/src/client/app/router.ts) 的键盘操作与滚动位置恢复。
- [Prism Autoloader](https://github.com/PrismJS/prism/blob/v1.30.0/plugins/autoloader/prism-autoloader.js) 的语言别名和依赖处理。
- [mark.js](https://github.com/julkue/mark.js/blob/8.11.1/src/lib/mark.js) 的跨文本节点范围计算。
- [github-markdown-css](https://github.com/sindresorhus/github-markdown-css/blob/v5.8.1/github-markdown.css) 的图片、表格与代码溢出处理。

## 许可证

MIT License
