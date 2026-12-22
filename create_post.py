"""从 Markdown 和目录元数据生成静态页面，保留 postN.html 的公开地址。"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape, unescape
from pathlib import Path
from string import Template
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
CONFIG = Path('posts-config.json')
PRODUCTS = Path('products.json')
RSS = Path('rss.xml')
SITE_URL = 'https://tokeiyo929.github.io/blog/'
MAX_ID = 2**53 - 1  # 与浏览器 Number.isSafeInteger 一致
TEMPLATE = Template((ROOT / 'templates/post.html').read_text(encoding='utf-8'))
POST_NAME = re.compile(r'post([1-9]\d*)\.(?:html|md)')
FRONT_MATTER = re.compile(
    r'^---[ \t]*\n((?:[A-Za-z_][\w-]*[ \t]*:[^\n]*\n)+)---[ \t]*(?:\n|$)'
)


def post_id(path):
    match = POST_NAME.fullmatch(Path(path).name)
    return int(match[1]) if match else None


def project_index():
    """只把检索和导航用到的字段写入文章目录，不重复产品图文。"""
    if not PRODUCTS.exists():
        return []
    source = json.loads(PRODUCTS.read_text(encoding='utf-8-sig'))
    if not isinstance(source, dict) or not isinstance(source.get('products'), list):
        raise ValueError('products.json 缺少 products 数组')
    index = []
    seen = set()
    for product in source['products']:
        if not isinstance(product, dict) or not isinstance(product.get('aliases', []), list):
            raise ValueError('产品或别名列表格式无效')
        for key in [product.get('name'), *product.get('aliases', [])]:
            if not isinstance(key, str) or not key.strip() or key in seen:
                raise ValueError(f'产品名或别名无效或重复：{key}')
            seen.add(key)
        index.append({k: product[k] for k in ('name', 'title', 'aliases') if k in product})
    return index


def load_posts_config():
    if not CONFIG.exists():
        return {'posts': []}
    config = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    if not isinstance(config, dict) or not isinstance(config.get('posts'), list):
        raise ValueError('posts-config.json 缺少 posts 数组')
    seen = set()
    for post in config['posts']:
        number = post.get('id') if isinstance(post, dict) else None
        if type(number) is not int or not 1 <= number <= MAX_ID or number in seen:
            raise ValueError(f'文章编号无效或重复：{number}')
        seen.add(number)
    last_id = config.get('last_id', 0)
    if type(last_id) is not int or not 0 <= last_id <= MAX_ID:
        raise ValueError('last_id 必须是有效的文章编号')
    return config


def write_file(path, data):
    """先在同目录写完，单文件替换失败时保留原件。"""
    if path.exists() and path.read_bytes() == data:
        return
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def sort_posts(posts):
    """目录统一按日期倒序、同日按编号倒序排列，保证重建结果稳定。"""
    posts.sort(key=lambda post: (post['date'], post['id']), reverse=True)


def save_config(config):
    data = json.dumps(config, ensure_ascii=False, indent=2)
    if CONFIG.exists() and CONFIG.read_text(encoding='utf-8-sig').strip() == data:
        return
    write_file(CONFIG, (data + '\n').encode('utf-8'))


def push_blog_facts():
    """可选的本地发布钩子，纯模板重建时跳过。"""
    script = os.environ.get('BLOG_PUSH_SCRIPT')
    if script:
        try:
            subprocess.run(['node', script], check=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'本地发布钩子失败：{error}', file=sys.stderr)


def parse_source(path):
    content = path.read_text(encoding='utf-8-sig')
    fields = {}
    front = FRONT_MATTER.match(content)
    if front:
        for line in front[1].splitlines():
            key, value = line.split(':', 1)
            fields[key.strip()] = value.strip().strip('"').strip("'")
        content = content[front.end():]
    if not content.strip():
        raise ValueError(f'{path} 缺少正文')
    return fields, content


def recover_metadata(number):
    """仅在目录缺失该条记录时，尝试从已有页面恢复旧标题和日期。"""
    page = Path(f'post{number}.html')
    if not page.exists():
        return {}
    html = page.read_text(encoding='utf-8')
    fields = {}
    title = re.search(r'<h1 class="article-title">(.*?)</h1>', html)
    published = re.search(r'<(?:time|span)\b[^>]*>(\d{4}-\d\d-\d\d)</(?:time|span)>', html)
    if title:
        fields['title'] = unescape(title[1])
    if published:
        fields['date'] = published[1]
    return fields


def build_post(path, number, previous=None):
    if not 1 <= number <= MAX_ID:
        raise ValueError(f'文章编号无效：{number}')
    fields, content = parse_source(path)
    old = previous or recover_metadata(number)
    heading = re.match(r'^#\s+([^\n]+)', content.lstrip())
    title = fields.get('title') or old.get('title') or (heading[1].strip() if heading else path.stem)
    published = fields.get('date') or old.get('date') or date.today().isoformat()
    published = datetime.strptime(published.replace('年', '-').replace('月', '-').rstrip('日'),
                                  '%Y-%m-%d').date().isoformat()
    post = {
        **old,
        'id': number,
        'title': title,
        'date': published,
        'category': fields.get('category', old.get('category', '其他')),
        'project': fields.get('project', old.get('project', '')),
    }
    post.pop('link', None)
    image = re.search(r'!\[[^]]*\]\(([^)\s]+)', content)
    cover = fields.get('cover_image') or (image[1] if image else None)
    post.pop('thumbnail', None)
    if cover:
        post['image'] = cover
    else:
        post.pop('image', None)
    return post


def render_page(post):
    return TEMPLATE.substitute(
        title=escape(post['title']), date=escape(post['date']),
        markdown=f"post{post['id']}.md",
    ).encode('utf-8')


def rfc822(date_text):
    """RSS 日期用 RFC 822 格式，固定 UTC 且不依赖本地语言环境。"""
    parsed = datetime.strptime(date_text, '%Y-%m-%d')
    return format_datetime(parsed.replace(tzinfo=timezone.utc))


def post_summary(number):
    """取正文第一个纯文本段作为订阅摘要，图片、代码块和分隔线跳过。"""
    source = Path(f'post{number}.md')
    try:
        text = FRONT_MATTER.sub('', source.read_text(encoding='utf-8-sig'), count=1)
    except OSError:
        return ''
    for paragraph in re.split(r'\n[ \t]*\n', text):
        body = ' '.join(line.strip() for line in paragraph.splitlines() if line.strip())
        if not body or body.startswith(('![', '```', '---')):
            continue
        body = re.sub(r'[*_`>]', '', re.sub(r'^#+\s*', '', body))
        return body[:300]
    return ''


def render_rss(posts):
    items = []
    for post in posts:
        link = f"{SITE_URL}post{post['id']}.html"
        summary = post_summary(post['id'])
        description = f'\n      <description>{escape(summary)}</description>' if summary else ''
        items.append(
            f"    <item>\n"
            f"      <title>{escape(post['title'])}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <guid isPermaLink=\"true\">{link}</guid>\n"
            f"      <pubDate>{rfc822(post['date'])}</pubDate>{description}\n"
            f"    </item>"
        )
    build = rfc822(posts[0]['date']) if posts else rfc822(date(1970, 1, 1).isoformat())
    data = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        '  <channel>\n'
        '    <title>技术博客</title>\n'
        f'    <link>{SITE_URL}</link>\n'
        '    <description>游戏客户端开发手记：Unity 实现细节、性能优化与工程规范解析。</description>\n'
        '    <language>zh-CN</language>\n'
        f'    <lastBuildDate>{build}</lastBuildDate>\n'
        + '\n'.join(items) + '\n'
        '  </channel>\n'
        '</rss>\n'
    )
    return data.encode('utf-8')


def rebuild():
    config = load_posts_config()
    config['projects'] = project_index()
    existing = {post['id']: post for post in config['posts']}
    sources = {post_id(p): p for p in Path('.').glob('post*.md') if post_id(p)}
    pages = {post_id(p) for p in Path('.').glob('post*.html') if post_id(p)}
    missing = (existing.keys() | pages) - sources.keys()
    if missing:
        raise ValueError(f'缺少 Markdown，未同步：{sorted(missing)}')
    if not sources:
        raise ValueError('没有找到 postN.md')
    order = sorted(sources.keys() - existing.keys(), reverse=True) + list(existing)
    posts = [build_post(sources[n], n, existing.get(n)) for n in order]
    sort_posts(posts)
    outputs = [(Path(f"post{post['id']}.html"), render_page(post)) for post in posts]
    for path, data in outputs:
        write_file(path, data)
    write_file(RSS, render_rss(posts))
    config['posts'] = posts
    save_config(config)
    print(f'已同步 {len(posts)} 篇文章')


def publish(path):
    if path.suffix.lower() != '.md' or not path.is_file():
        raise ValueError(f'需要已有的 Markdown 文件：{path}')
    config = load_posts_config()
    config['projects'] = project_index()
    posts = config['posts']
    existing = {post['id']: post for post in posts}
    occupied = set(existing) | {post_id(p) for p in Path('.').glob('post*.*') if post_id(p)}
    # 只有本站目录里的编号文件才代表原文，外部同名文件按导入处理。
    number = post_id(path) if path.parent.resolve() == Path.cwd() else None
    if not number and re.fullmatch(r'post\d+\.md', path.name, re.IGNORECASE) and path.parent.resolve() == Path.cwd():
        raise ValueError('文章文件名应为 postN.md，编号从 1 开始且不带前导零')
    if not number:
        number = max(config.get('last_id', 0), max(occupied, default=0)) + 1
    post = build_post(path, number, existing.get(number))
    matches = [p for p in posts if p['title'] == post['title'] and p['id'] != number]
    if matches:
        if len(matches) != 1 or number in occupied:
            raise ValueError('标题与其他文章重复，请指定唯一标题')
        number = matches[0]['id']
        if input(f'存在同名文章，覆盖 post{number}.md？[y/N] ').strip().lower() != 'y':
            return
        post = build_post(path, number, matches[0])
    page = render_page(post)
    if number in existing:
        posts[posts.index(existing[number])] = post
    else:
        posts.append(post)
    sort_posts(posts)
    target = Path(f'post{number}.md')
    if target.resolve() != path.resolve():
        write_file(target, path.read_bytes())
    write_file(target.with_suffix('.html'), page)
    write_file(RSS, render_rss(posts))
    save_config(config)
    print(f"已保存 post{number}.html 和文章目录：{post['title']}")
    push_blog_facts()


def list_posts(posts):
    for post in posts:
        number = post['id']
        missing = [ext for ext in ('md', 'html') if not Path(f'post{number}.{ext}').exists()]
        status = f"（缺少 {', '.join(missing)}）" if missing else ''
        print(f"[{number}] {post['title']}  {post['date']}  {post.get('project', '')} {status}")
    print(f'共 {len(posts)} 篇文章')


def delete_post(config):
    list_posts(config['posts'])
    number = int(input('要删除的文章编号：'))
    post = next((p for p in config['posts'] if p['id'] == number), None)
    if not post:
        raise ValueError('找不到该文章')
    if input(f"删除《{post['title']}》的正文、页面和目录记录？[y/N] ").strip().lower() != 'y':
        return
    config['posts'].remove(post)
    # 自动编号不复用已删除的 URL，避免旧链接和本机批注落到新文章。
    config['last_id'] = max(number, config.get('last_id', 0))
    save_config(config)
    for ext in ('html', 'md'):
        Path(f'post{number}.{ext}').unlink(missing_ok=True)
    print('已删除文章')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('source', nargs='?', type=Path, help='新稿或现有 postN.md')
    actions.add_argument('--rebuild', action='store_true', help='同步目录并重建全部页面')
    actions.add_argument('--list', action='store_true', help='查看文章状态')
    args = parser.parse_args()
    if args.source:
        args.source = args.source.resolve()
    os.chdir(ROOT)
    if args.rebuild:
        return rebuild()
    if args.list:
        return list_posts(load_posts_config()['posts'])
    if args.source:
        return publish(args.source)

    print('1. 生成或更新文章   2. 删除文章   3. 查看列表   4. 同步并重建全部页面')
    choice = input('请选择 [1]：').strip() or '1'
    if choice == '1':
        files = sorted(p for p in Path('.').glob('*.md') if p.name not in {'README.md', 'PRODUCT.md'})
        for i, path in enumerate(files, 1):
            print(f'{i}. {path}')
        value = input('Markdown 文件序号或路径：').strip().strip('"')
        if value.isdigit() and 1 <= int(value) <= len(files):
            return publish(files[int(value) - 1])
        return publish(Path(value))
    if choice == '2':
        return delete_post(load_posts_config())
    if choice == '3':
        return list_posts(load_posts_config()['posts'])
    if choice == '4':
        if input('同步目录并重建所有页面？[Y/n] ').strip().lower() in ('', 'y'):
            rebuild()
            push_blog_facts()
        return
    raise ValueError('无效选项')


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    try:
        main()
    except (OSError, ValueError, EOFError) as error:
        sys.exit(f'操作失败：{error}')
    except KeyboardInterrupt:
        sys.exit('已取消')
