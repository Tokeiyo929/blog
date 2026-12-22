"""本地 Chrome 回归检查，所有外部请求均拦截。"""
import json
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright, expect


ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f'http://127.0.0.1:{server.server_port}/'
        driver = sync_playwright().start()
        cls.addClassCleanup(driver.stop)
        cls.browser = driver.chromium.launch(channel='chrome')
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = page = self.browser.new_page(viewport={'width': 375, 'height': 740})
        self.addCleanup(page.context.close)
        self.errors = []
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.url) else r.abort())
        page.set_default_timeout(5000)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_site(self):
        page = self.page
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        posts.sort(key=lambda p: p['date'], reverse=True)
        page.goto(self.url)
        expect(page.locator('.post-card:visible')).to_have_count(len(posts))
        for i, post in enumerate(posts):
            with self.subTest(post=post['id']):
                page.goto(self.url + f"post{post['id']}.html")
                expect(page.locator('#markdown-content')).to_be_visible()
                images = page.locator('#markdown-content img').evaluate_all(
                    'images => images.map(image => image.getAttribute("src"))')
                for src in images:
                    if not src.startswith(('data:', 'https://')):
                        self.assertTrue((ROOT / src).is_file(), src)
                expect(page.locator('h1')).to_have_text(post['title'])
                expect(page.locator('.post-nav a')).to_have_count(2 if 0 < i < len(posts)-1 else 1)
                if i:
                    expect(page.locator('[rel=prev] strong')).to_have_text(posts[i-1]['title'])
                if i < len(posts)-1:
                    expect(page.locator('[rel=next] strong')).to_have_text(posts[i+1]['title'])
                if page.locator('pre code').count():
                    expect(page.locator('pre .line-numbers-rows').first).to_be_attached()
                if not page.locator('pre code').count():
                    self.assertFalse(page.evaluate('!!window.Prism'))
                for width in (320, 768, 1280):
                    page.set_viewport_size({'width': width, 'height': 740})
                    self.assertTrue(page.evaluate('''() => [document.documentElement,
                        document.querySelector('#markdown-content')].every(
                            el => el.scrollWidth <= el.clientWidth + 1)'''), width)

    def test_search_navigation(self):
        page = self.page
        page.goto(self.url)
        search = page.locator('#search-input')
        expect(search).to_be_enabled()
        page.evaluate('window.originalCard = document.querySelector(".post-card")')
        search.fill('不存在的文章')
        expect(page.locator('#empty-state')).to_be_visible()
        search.fill('地球防卫队')
        self.assertTrue(page.evaluate('originalCard === document.querySelector(".post-card")'))
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        matching = sorted((p for p in posts
                           if '地球防卫队' in ' '.join(p[key] for key in ('title', 'category', 'date', 'project'))),
                          key=lambda p: p['date'], reverse=True)
        expect(page.locator('.post-card:visible')).to_have_count(len(matching))
        search.press('ArrowDown')
        expect(page.locator('.post-card-link').first).to_be_focused()
        page.keyboard.press('Enter')
        page.wait_for_url(self.url + f"post{matching[0]['id']}.html?*")
        page.locator('[rel=next]').click()
        page.wait_for_url(self.url + f"post{matching[1]['id']}.html?*")
        page.locator('.side-back').click()
        expect(search).to_have_value('地球防卫队')
        expect(page.locator(f"#post-{matching[1]['id']} a")).to_be_focused()
        search.press('Escape')
        expect(search).to_have_value('')
        expect(page.locator('#empty-state')).to_be_hidden()

    def test_retry(self):
        page = self.page
        page.route('**/posts-config.json', lambda r: r.fulfill(status=503), times=1)
        page.goto(self.url)
        page.locator('#retry-load').click()
        expect(page.locator('#search-input')).to_be_enabled()
        page.route('**/post33.md', lambda r: r.fulfill(status=404), times=1)
        page.locator('#post-33 a').click()
        expect(page.locator('#error-message')).to_contain_text('404')
        page.locator('#retry-load').click()
        expect(page.locator('#markdown-content')).to_be_visible()
        expect(page.locator('#reading-time')).to_have_count(1)
        expect(page.locator('.post-nav')).to_have_count(1)

    def test_products(self):
        page = self.page
        products = json.loads((ROOT / 'products.json').read_text('utf-8'))['products']
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        posts.sort(key=lambda p: p['date'], reverse=True)
        page.goto(self.url + 'products.html')
        expect(page.locator('.product')).to_have_count(len(products))
        expect(page.locator('#product-count')).to_have_text(f'共 {len(products)} 款产品')
        for i, product in enumerate(products):
            section = page.locator('.product').nth(i)
            expect(section.locator('.product-name')).to_have_text(product.get('title', product['name']))
            expect(section.locator('.product-tag')).to_have_text(product['tags'])
            icons = section.locator('.product-icon')
            if product.get('icon'):
                expect(icons).to_have_count(1)
                self.assertTrue((ROOT / product['icon']).is_file(), product['icon'])
            else:
                expect(icons).to_have_count(0)
            gallery = section.locator('.product-gallery img')
            expect(gallery).to_have_count(len(product.get('images', [])))
            for image in product.get('images', []):
                self.assertTrue((ROOT / image['src']).is_file(), image['src'])
            links = section.locator('.product-link')
            if product.get('link'):
                expect(links).to_have_count(1)
                expect(links).to_have_attribute('href', product['link'])
            else:
                expect(links).to_have_count(0)
            qr_links = section.locator('.product-qr')
            if product.get('qr'):
                expect(qr_links).to_be_visible()
                expect(qr_links).to_have_attribute('href', product['qr'])
                self.assertTrue((ROOT / product['qr']).is_file(), product['qr'])
            else:
                expect(qr_links).to_have_count(0)
            names = [product['name'], *product.get('aliases', [])]
            expect(section.locator('li')).to_have_count(
                sum(1 for p in posts if p.get('project') in names))
        links = page.locator('.product-posts a').evaluate_all(
            'links => links.map(link => link.getAttribute("href"))')
        for href in links:
            self.assertTrue((ROOT / href.removeprefix(self.url).split('?')[0]).is_file(), href)
        for width in (320, 768, 1280):
            page.set_viewport_size({'width': width, 'height': 740})
            self.assertTrue(page.evaluate('''() => [document.documentElement,
                document.querySelector('#product-list')].every(
                    el => el.scrollWidth <= el.clientWidth + 1)'''), width)
        page.goto(self.url)
        expect(page.locator('.site-nav a', has_text='文章')).to_have_attribute('aria-current', 'page')
        expect(page.locator('.site-nav a', has_text='产品')).not_to_have_attribute('aria-current', 'page')
        page.locator('.site-nav a', has_text='产品').click()
        page.wait_for_url(self.url + 'products.html')
        expect(page.locator('.site-nav a[aria-current=page]')).to_have_text('产品')

    def test_products_retry(self):
        page = self.page
        page.route('**/products.json', lambda r: r.fulfill(status=503), times=1)
        page.goto(self.url + 'products.html')
        expect(page.locator('#product-count')).to_contain_text('加载失败')
        page.locator('#retry-load').click()
        expect(page.locator('.product').first).to_be_visible()
        expect(page.locator('#retry-load')).to_be_hidden()

    def test_sync_merges_legacy_keys_and_preserves_deletions(self):
        page = self.page
        page.route('**/post33.md', lambda r: r.fulfill(body='甲乙丙丁戊己', content_type='text/plain'))
        notes = [{'id': str(i), 'text': t, 'createdAt': i + 1, 'note': t}
                 for i, t in enumerate(['甲', '丙', '戊'])]
        remote = {'post33.html': notes, 'post2.html': [notes[0]]}
        local = {'/blog/post33.html': [{**notes[1], 'deletedAt': 10}]}
        page.add_init_script(f'''localStorage.setItem('blog-annotations', JSON.stringify({json.dumps(local)}));
            localStorage.setItem('blog-anno-cloud', JSON.stringify({{token: "mock"}}));''')
        writes = []

        def mock_gist(route):
            if route.request.method == 'PATCH':
                writes.append(json.loads(route.request.post_data_json['files']['annotations.json']['content']))
            route.fulfill(json={'files': {'annotations.json': {'content': json.dumps(remote)}}},
                          headers={'Access-Control-Allow-Origin': '*'})

        page.route('https://api.github.com/gists/*', mock_gist)
        with page.expect_response(lambda response: response.request.method == 'PATCH'):
            page.goto(self.url + 'post33.html')
        expect(page.locator('mark')).to_have_text(['甲', '戊'])
        self.assertEqual(writes[0]['post33.html'][1]['deletedAt'], 10)
        self.assertEqual(writes[0]['post2.html'], remote['post2.html'])

    def test_copy_and_annotations(self):
        page = self.page
        page.route('**/post33.md', lambda r: r.fulfill(
            body='开头 **中间** 结尾多余文字\n\n~~~ts\nlet i = 1;\n~~~', content_type='text/plain'))
        page.goto(self.url + 'post33.html')
        expect(page.locator('pre .token.keyword')).to_be_visible()
        page.evaluate('navigator.clipboard.writeText = async text => window.copied = text')
        button = page.locator('.code-copy-button')
        button.click()
        expect(button).to_have_text('已复制')
        self.assertEqual(page.evaluate('window.copied'), 'let i = 1;\n')
        page.evaluate('''() => {
            navigator.clipboard.writeText = () => Promise.reject();
            document.execCommand = () => { throw Error("denied"); };
        }''')
        button.click()
        expect(button).to_have_text('复制失败')
        expect(page.locator('textarea')).to_have_count(0)

        def annotate():
            page.evaluate('''() => {
                const p = document.querySelector('#markdown-content p');
                getSelection().setBaseAndExtent(p.firstChild, 1, p.lastChild, 3);
            }''')
            page.locator('.anno-bubble').click()
            expect(page.locator('.anno-input')).to_be_focused()
            page.locator('.anno-input').fill('测试批注')
            page.locator('.anno-save').click()
            expect(page.locator('mark')).to_have_count(3)
            self.assertEqual(''.join(page.locator('mark').all_text_contents()), '头 中间 结尾')

        annotate()
        page.reload()
        expect(page.locator('mark')).to_have_count(3)
        page.locator('mark').first.click()
        expect(page.locator('.anno-note')).to_have_text('测试批注')
        page.locator('.anno-del').click()
        expect(page.locator('mark')).to_have_count(0)
        annotate()
        notes = page.evaluate('JSON.parse(localStorage["blog-annotations"])["post33.html"]')
        self.assertEqual(len(notes), 2)
        self.assertIn('deletedAt', notes[0])


if __name__ == '__main__':
    unittest.main()
