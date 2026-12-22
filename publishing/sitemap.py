"""生成 sitemap 0.9 站点地图，与 RSS 共用同一份文章目录。"""

from publishing.feed import SITE_URL


def render_sitemap(posts):
    """首页与文章页各占一个 url，lastmod 取文章日期；空目录时省略 lastmod。"""
    entries = []
    latest = posts[0]['date'] if posts else ''
    for loc, lastmod in [(SITE_URL, latest)] + [
            (f'{SITE_URL}post{post["id"]}.html', post['date']) for post in posts]:
        mod = f'\n      <lastmod>{lastmod}</lastmod>' if lastmod else ''
        entries.append(f'    <url>\n      <loc>{loc}</loc>{mod}\n    </url>')
    data = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '\n'.join(entries) + '\n'
        '</urlset>\n'
    )
    return data.encode('utf-8')
