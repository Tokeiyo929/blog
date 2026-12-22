"""从已读取的文章正文生成稳定的 RSS 2.0 订阅。"""

import re
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape

import markdown

SITE_URL = 'https://tokeiyo929.github.io/blog/'


def rfc822(date_text):
    """RSS 日期用 RFC 822 格式，固定 UTC 且不依赖本地语言环境。"""
    parsed = datetime.strptime(date_text, '%Y-%m-%d')
    return format_datetime(parsed.replace(tzinfo=timezone.utc))


def summary(text):
    """跳过完整的围栏代码段，避免将代码内的空行当成段落边界。"""
    fence = ''
    lines = []
    for line in text.splitlines():
        if fence:
            marker = line.strip()
            if marker.startswith(fence) and not marker.strip(fence[0]):
                fence = ''
            continue
        marker = re.match(r' {0,3}(`{3,}|~{3,})', line)
        if marker:
            if lines:
                break
            fence = marker[1]
        elif line.strip() and not line.lstrip().startswith(('![', '---')):
            lines.append(line.strip())
        elif lines:
            break
    body = ' '.join(lines)
    return re.sub(r'[*_`>]', '', re.sub(r'^#+\s*', '', body))[:300]


def full_text(text):
    """markdown 转 HTML 全文，站内相对路径改写成绝对 URL，供 RSS 阅读器直读。

    Pelican 全文订阅（RSS_FEED_SUMMARY=False）同款做法：正文进 content:encoded。
    """
    html = markdown.markdown(text, extensions=['fenced_code', 'tables'])
    return re.sub(r'(src|href)="images/', rf'\1="{SITE_URL}images/', html)


def render_feed(posts, bodies):
    items = []
    for post in posts:
        link = f"{SITE_URL}post{post['id']}.html"
        excerpt = summary(bodies[post['id']])
        description = f'\n      <description>{escape(excerpt)}</description>' if excerpt else ''
        encoded = f'\n      <content:encoded>{escape(full_text(bodies[post["id"]]))}</content:encoded>'
        items.append(
            f"    <item>\n"
            f"      <title>{escape(post['title'])}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <guid isPermaLink=\"true\">{link}</guid>\n"
            f"      <pubDate>{rfc822(post['date'])}</pubDate>{description}{encoded}\n"
            f"    </item>"
        )
    build = rfc822(posts[0]['date']) if posts else rfc822('1970-01-01')
    data = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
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
