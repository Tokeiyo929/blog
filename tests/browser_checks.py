"""本地 Chrome 或 Edge 回归检查，所有外部请求均拦截。"""
import json
import os
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright, expect


ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        # 模拟 GitHub Pages 的仓库子路径。根路径请求由浏览器测试拦截。
        return super().translate_path(path.removeprefix('/blog'))

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            # 翻页会取消尚未完成的懒加载图片传输。
            pass

    def log_message(self, *args):
        pass


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.url = f'http://127.0.0.1:{server.server_port}/blog/'
        driver = sync_playwright().start()
        cls.addClassCleanup(driver.stop)
        cls.browser = driver.chromium.launch(channel=os.environ.get('BLOG_BROWSER', 'chrome'))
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
        expect(page.locator('.post-row:visible')).to_have_count(len(posts))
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
        expect(page.locator('.post-row').first).to_be_visible()
        search = page.locator('#search-input')
        page.evaluate('window.originalRow = document.querySelector(".post-row")')
        search.fill('不存在的文章')
        expect(page.locator('#empty-state')).to_be_visible()
        search.fill('地球防卫队')
        self.assertTrue(page.evaluate('originalRow === document.querySelector(".post-row")'))
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        matching = sorted((p for p in posts
                           if '地球防卫队' in ' '.join(p[key] for key in ('title', 'category', 'date', 'project'))),
                          key=lambda p: p['date'], reverse=True)
        expect(page.locator('.post-row:visible')).to_have_count(len(matching))
        search.press('ArrowDown')
        expect(page.locator(f"#post-{matching[0]['id']} a")).to_be_focused()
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
        expect(page.locator('.post-row').first).to_be_visible()
        page.route('**/post33.md', lambda r: r.fulfill(status=404), times=1)
        page.locator('#post-33 a').click()
        expect(page.locator('#error-message')).to_contain_text('404')
        page.locator('#retry-load').click()
        expect(page.locator('#markdown-content')).to_be_visible()
        expect(page.locator('#reading-time')).to_have_count(1)
        expect(page.locator('.post-nav')).to_have_count(1)

    def test_search_terms_history_and_keyboard(self):
        page = self.page
        page.goto(self.url)
        expect(page.locator('.post-row').first).to_be_visible()
        search = page.locator('#search-input')
        search.fill('2026   地球防卫队')
        cards = page.locator('.post-row:visible a')
        self.assertGreater(cards.count(), 2)
        search.press('ArrowDown')
        expect(cards.first).to_be_focused()
        page.keyboard.press('ArrowUp')
        expect(search).to_be_focused()
        search.press('Enter')
        expect(page.locator('[rel=next]')).to_be_visible()
        page.go_back()
        expect(search).to_have_value('2026   地球防卫队')
        last = cards.last
        last.focus()
        page.evaluate('scrollTo(0, document.body.scrollHeight)')
        position = page.evaluate('window.scrollY')
        self.assertGreater(position, 0)
        last.press('Enter')
        expect(page.locator('#markdown-content')).to_be_visible()
        page.go_back()
        expect(last).to_be_focused()
        self.assertAlmostEqual(position, page.evaluate('window.scrollY'), delta=2)
        last.press('Escape')
        expect(search).to_be_focused()
        expect(search).to_have_value('')
        self.assertEqual(page.evaluate('window.scrollY'), 0)

    def test_search_composition_and_empty_result(self):
        page = self.page
        page.goto(self.url)
        expect(page.locator('.post-row').first).to_be_visible()
        search = page.locator('#search-input')
        search.evaluate('''el => {
            el.focus();
            el.value = "diqiu";
            el.dispatchEvent(new InputEvent("input", {bubbles: true, isComposing: true}));
            el.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true, isComposing: true}));
        }''')
        self.assertEqual(page.url, self.url)
        search.evaluate('''el => {
            el.value = "地球防卫队";
            el.dispatchEvent(new CompositionEvent("compositionend", {bubbles: true}));
        }''')
        expect(page.locator('.post-row:visible').first).to_contain_text('地球防卫队')
        search.fill('找不到的词')
        search.press('ArrowDown')
        search.press('Enter')
        expect(search).to_be_focused()
        expect(page.locator('#empty-state')).to_be_visible()
        search.press('Escape')
        self.assertEqual(page.url, self.url)

    def test_product_display_name_search_and_navigation(self):
        page = self.page
        requests = []
        page.on('request', lambda req: requests.append(req.url))
        page.goto(self.url)
        expect(page.locator('.post-row').first).to_be_visible()
        search = page.locator('#search-input')
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        related = sorted((p for p in posts if p['project'] == 'rungoddness'),
                         key=lambda p: p['date'], reverse=True)
        for term in ('rungoddness', 'Run Goddess', 'Ｒｕｎ！ Ｇｏｄｄｅｓｓ', 'Run! Goddess'):
            search.fill(term)
            expect(page.locator('.post-row:visible .project-tag')).to_have_text(['Run! Goddess'] * len(related))
        search.press('Enter')
        expect(page.locator('[rel=next] strong')).to_have_text(related[1]['title'])
        page.locator('[rel=next]').click()
        expect(page.locator('h1')).to_have_text(related[1]['title'])
        page.locator('.side-back').click()
        expect(search).to_have_value('Run! Goddess')
        expect(page.locator(f"#post-{related[1]['id']} a")).to_be_focused()
        self.assertNotIn(self.url + 'products.json', requests)

    def test_reading_position_and_outline(self):
        page = self.page
        for number in (33, 7):
            with self.subTest(article=number):
                page.goto(self.url + f'post{number}.html')
                page.wait_for_load_state('networkidle')
                page.evaluate('scrollTo(0, 2350)')
                page.wait_for_function('window.scrollY > 2000')
                expect(page.locator('.side-back')).to_be_in_viewport()
                before = page.evaluate('scrollY')
                page.goto(self.url + 'post34.html')
                page.go_back()
                page.wait_for_load_state('networkidle')
                self.assertAlmostEqual(before, page.evaluate('scrollY'), delta=2)
        summary = page.locator('.outline summary')
        summary.press('Enter')
        expect(page.locator('.outline-links [aria-current=location]')).to_have_count(1)
        page.keyboard.press('Escape')
        expect(summary).to_be_focused()
        expect(page.locator('.outline-links')).to_be_hidden()
        summary.press('Enter')
        links = page.locator('.outline-links a')
        target = page.locator('#markdown-content :is(h2,h3)').nth(1)
        links.nth(2).click()
        expect(target).to_be_focused()
        expect(page.locator('.outline-links')).to_be_hidden()
        # 锚点滚动是 smooth 动画，等目标行进到吸顶导航下方再量。
        page.wait_for_function('''() => {
            const el = document.getElementById(decodeURIComponent(location.hash.slice(1)));
            return el && el.getBoundingClientRect().top >= document.querySelector('.reading-nav').getBoundingClientRect().height;
        }''')
        self.assertGreaterEqual(target.bounding_box()['y'], page.locator('.reading-nav').bounding_box()['height'])
        self.assertTrue(page.evaluate('decodeURIComponent(location.hash.slice(1)) === document.activeElement.id'))
        summary.press('Enter')
        links.first.click()
        expect(page.locator('.article-header')).to_be_in_viewport()
        page.goto(self.url + 'post11.html')
        expect(page.locator('#markdown-content')).to_be_visible()
        expect(summary).to_be_hidden()

    def test_outline_current_section_at_end(self):
        page = self.page
        body = '## 开始\n\n' + '正文\n\n' * 30 + '## 结尾\n\n短段落'
        page.route('**/post33.md', lambda route: route.fulfill(body=body, content_type='text/plain'))
        page.goto(self.url + 'post33.html')
        page.locator('summary').click()
        page.locator('.outline-links a').last.click()
        expect(page.locator('#结尾')).to_be_in_viewport()
        page.locator('summary').evaluate('summary => summary.click()')
        expect(page.locator('.outline-links [aria-current]')).to_have_text('结尾')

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
            if product.get('note'):
                expect(section.locator('.product-note')).to_be_visible()
                expect(section.locator('.product-note')).to_have_text(product['note'])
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

    def test_products_independent_retry_and_reading_context(self):
        page = self.page
        page.goto(self.url + '?q=Unity')
        expect(page.locator('#search-input')).to_be_enabled()
        page.route('**/posts-config.json', lambda route: route.fulfill(status=503), times=1)
        page.locator('.site-nav a', has_text='产品').click()
        expect(page.locator('#product-count')).to_contain_text('相关手记加载失败')
        first = page.locator('.product').first
        expect(first).to_be_visible()
        expect(first.locator('.product-posts')).to_be_hidden()
        page.evaluate('window.firstProduct = document.querySelector(".product")')
        page.locator('#retry-load').click()
        links = first.locator('.product-posts a')
        expect(links.first).to_be_visible()
        self.assertTrue(page.evaluate('firstProduct === document.querySelector(".product")'))
        second = links.nth(1).text_content()
        links.first.click()
        expect(page.locator('[rel=prev]')).to_have_count(0)
        expect(page.locator('[rel=next] strong')).to_have_text(second)
        page.locator('[rel=next]').click()
        expect(page.locator('h1')).to_have_text(second)
        page.get_by_role('link', name='返回产品列表').click()
        expect(links.nth(1)).to_be_focused()
        page.locator('.site-nav a', has_text='文章').click()
        expect(page.locator('#search-input')).to_have_value('Unity')

    def test_gallery_keyboard_and_focus(self):
        page = self.page
        page.goto(self.url + 'products.html')
        buttons = page.locator('.product').first.locator('.product-gallery button')
        buttons.first.press('Enter')
        preview = page.get_by_role('dialog')
        expect(preview).to_be_visible()
        expect(preview.locator('img')).to_have_attribute('src', buttons.first.locator('img').get_attribute('src'))
        page.keyboard.press('ArrowRight')
        expect(preview.locator('img')).to_have_attribute('src', buttons.nth(1).locator('img').get_attribute('src'))
        page.keyboard.press('Escape')
        expect(preview).to_be_hidden()
        expect(buttons.first).to_be_focused()

    def test_article_fragments_languages_and_stale_search(self):
        page = self.page
        body = ('## 同一标题\n\n' + '文字\n\n' * 30 + '## 同一标题\n\n' +
                '~~~java\npublic class Main {}\n~~~\n\n~~~dotnet\npublic int x;\n~~~\n\n' +
                '正文\n\n' * 30)
        page.route('**/post33.md', lambda route: route.fulfill(body=body, content_type='text/plain'))
        page.goto(self.url + 'post33.html?q=absent#同一标题-1')
        expect(page.locator('#同一标题-1')).to_be_in_viewport()
        expect(page.locator('code.language-java .keyword').first).to_have_text('public')
        expect(page.locator('code.language-csharp .keyword').first).to_have_text('public')
        expect(page.locator('.post-nav')).to_be_visible()
        expect(page.locator('.side-back')).to_have_attribute('href', self.url + 'index.html#post-33')

    def test_missing_annotations_does_not_block_reading_or_copy(self):
        page = self.page
        requests = []
        page.on('request', lambda req: requests.append(req.url))
        page.route('**/annotation-store.js', lambda route: route.fulfill(status=503))
        page.route('**/post33.md', lambda route: route.fulfill(
            body='测试正文\n\n~~~ts\nconst answer = 42;\n~~~', content_type='text/plain'))
        page.goto(self.url + 'post33.html')
        expect(page.locator('#markdown-content p')).to_have_text('测试正文')
        expect(page.locator('pre .token.keyword')).to_be_visible()
        expect(page.locator('.code-copy-button')).to_be_enabled()
        self.assertEqual(requests.count(self.url + 'post33.md'), 1)

    def test_overlapping_notes_and_dialog_focus(self):
        page = self.page
        page.route('**/post33.md', lambda route: route.fulfill(body='甲乙丙丁', content_type='text/plain'))
        data = {'post33.html': [{'id': 'a', 'note': '第一条', 'text': '甲乙丙', 'createdAt': 1},
                                {'id': 'b', 'note': '第二条', 'text': '乙丙丁', 'createdAt': 2}]}
        page.add_init_script(f"localStorage.setItem('blog-annotations', JSON.stringify({json.dumps(data)}))")
        page.goto(self.url + 'post33.html')
        marks = page.locator('mark')
        expect(marks).to_have_text(['甲', '乙丙', '丁'])
        expect(page.locator('mark mark')).to_have_count(0)
        marks.nth(1).press('Enter')
        expect(page.locator('.anno-note')).to_have_text(['第一条', '第二条'])
        page.keyboard.press('Escape')
        expect(marks.nth(1)).to_be_focused()
        marks.nth(1).click()
        page.locator('.anno-del').first.click()
        expect(marks).to_have_text(['乙丙丁'])
        expect(page.locator('#markdown-content p')).to_have_text('甲乙丙丁')

    def test_annotation_storage_failure_preserves_draft(self):
        page = self.page
        page.route('**/post33.md', lambda route: route.fulfill(body='选中这段文字', content_type='text/plain'))
        page.goto(self.url + 'post33.html')
        expect(page.locator('#markdown-content')).to_be_visible()
        page.evaluate('''() => {
            Storage.prototype.setItem = () => { throw Error('denied'); };
            getSelection().selectAllChildren(document.querySelector('#markdown-content p'));
        }''')
        page.locator('.anno-bubble').click()
        editor = page.locator('.anno-input')
        editor.fill('保留草稿')
        editor.press('Control+Enter')
        expect(page.locator('dialog [role=alert]')).to_be_visible()
        expect(editor).to_have_value('保留草稿')
        editor.press('Escape')
        expect(page.locator('dialog')).to_have_count(0)
        expect(page.locator('mark')).to_have_count(0)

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

    def test_damaged_other_article_does_not_block_local_notes(self):
        page = self.page
        page.route('**/post33.md', lambda route: route.fulfill(body='测试文字', content_type='text/plain'))
        data = {'/blog/post33.html': [{'id': 'a', 'note': '保留内容', 'text': '测试', 'createdAt': 1}],
                'post34.html': None, '/blog/post2.html': []}
        page.add_init_script(f"localStorage.setItem('blog-annotations', JSON.stringify({json.dumps(data)}))")
        page.goto(self.url + 'post33.html')
        page.locator('mark').click()
        expect(page.locator('.anno-note')).to_have_text('保留内容')
        page.locator('.anno-del').click()
        expect(page.locator('mark')).to_have_count(0)
        result = page.evaluate('JSON.parse(localStorage["blog-annotations"])')
        self.assertIn('deletedAt', result.pop('post33.html')[0])
        self.assertEqual(result, {'post34.html': None, '/blog/post2.html': []})

    def test_disabling_sync_ignores_inflight_response(self):
        page = self.page
        page.route('**/post33.md', lambda route: route.fulfill(body='测试文字', content_type='text/plain'))
        page.add_init_script('''localStorage.setItem('blog-anno-cloud', JSON.stringify({token: 'mock'}))''')
        requests = []

        def disable_sync(route):
            requests.append(route.request.method)
            page.evaluate("localStorage.removeItem('blog-anno-cloud')")
            remote = {'post33.html': [{'id': '1', 'text': '测试', 'note': '远端内容', 'createdAt': 1}]}
            route.fulfill(json={'files': {'annotations.json': {'content': json.dumps(remote)}}},
                          headers={'Access-Control-Allow-Origin': '*'})

        page.route('https://api.github.com/gists/*', disable_sync)
        page.goto(self.url + 'post33.html')
        page.wait_for_load_state('networkidle')
        self.assertEqual(requests, ['GET'])
        self.assertIsNone(page.evaluate("localStorage.getItem('blog-annotations')"))
        expect(page.locator('mark')).to_have_count(0)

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

    def test_rss_discovery_and_404_page(self):
        page = self.page
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        href = 'https://tokeiyo929.github.io/blog/rss.xml'
        for path in ('', 'products.html', 'post21.html'):
            page.goto(self.url + path)
            link_href = page.evaluate('''() => {
                const link = document.querySelector('link[rel="alternate"][type="application/rss+xml"]');
                return link ? link.href : '';
            }''')
            self.assertEqual(link_href, href, path)
        rss = page.evaluate("() => fetch('rss.xml').then(r => r.text())")
        self.assertEqual(rss.count('<item>'), len(posts))
        self.assertIn(f'https://tokeiyo929.github.io/blog/post{posts[0]["id"]}.html', rss)
        page.goto(self.url + '404.html')
        expect(page.locator('.not-found strong')).to_have_text('404')
        expect(page.locator('.site-header .site-nav')).to_be_visible()
        self.assertEqual(page.locator('.not-found .button').get_attribute('href'), './index.html')


if __name__ == '__main__':
    unittest.main()
