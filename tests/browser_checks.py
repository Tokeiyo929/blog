"""本地 Chrome 或 Edge 回归检查，所有外部请求均拦截。"""
import json
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright, expect


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from run_server import PreviewHandler

# 镜像 products.js 的 tagLabel：「平台:状态」→ 显示文案（0=计划只靠灰色，不加文案）。
TAG_LABELS = {'wechat': '微信小游戏', 'douyin': '抖音小游戏', 'googleplay': 'Google Play'}


def tag_label(tag):
    platform, _, _ = tag.partition(':')
    return TAG_LABELS.get(platform, platform)


class QuietHandler(PreviewHandler):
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
        server = ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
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

    def test_retry(self):
        page = self.page
        page.route('**/post33.md', lambda r: r.fulfill(status=404), times=1)
        page.goto(self.url + 'post33.html')
        expect(page.locator('#error-message')).to_contain_text('404')
        page.locator('#retry-load').click()
        expect(page.locator('#markdown-content')).to_be_visible()
        expect(page.locator('#reading-time')).to_have_count(1)
        expect(page.locator('.post-nav')).to_have_count(1)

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
        # 镜像 catalog.js：产品按立项起点从新到老排。
        products.sort(key=lambda p: p.get('start') or '', reverse=True)
        posts = json.loads((ROOT / 'posts-config.json').read_text('utf-8'))['posts']
        posts.sort(key=lambda p: p['date'], reverse=True)
        page.goto(self.url)
        expect(page.locator('.product')).to_have_count(len(products))
        expect(page.locator('#product-count')).to_have_text(f'共 {len(products)} 款产品')
        for i, product in enumerate(products):
            section = page.locator('.product').nth(i)
            expect(section.locator('.product-name')).to_have_text(product.get('title', product['name']))
            expect(section.locator('.product-tag')).to_have_text([tag_label(t) for t in product['tags']])
            live = sum(1 for t in product['tags'] if not t.endswith(':0'))
            expect(section.locator('.product-tag-live')).to_have_count(live)
            expect(section.locator('.product-tag-planned')).to_have_count(len(product['tags']) - live)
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
                if image.get('preview'):
                    self.assertLess((ROOT / image['preview']).stat().st_size, (ROOT / image['src']).stat().st_size)
            links = section.locator('.product-link')
            if product.get('link'):
                expect(links).to_have_count(1)
                expect(links).to_have_attribute('href', product['link'])
            else:
                expect(links).to_have_count(0)
            qr_links = section.locator('.product-qr')
            expect(qr_links).to_have_count(sum(bool(product.get(f)) for f in ('qr', 'douyin_qr')))
            for field, variant in (('qr', 'wechat'), ('douyin_qr', 'douyin')):
                if product.get(field):
                    slot = section.locator(f'.product-qr.{variant}')
                    expect(slot).to_be_visible()
                    expect(slot).to_have_attribute('href', product[field])
                    self.assertTrue((ROOT / product[field]).is_file(), product[field])
            names = [product['name'], *product.get('aliases', [])]
            expect(section.locator('li')).to_have_count(
                sum(1 for p in posts if p.get('project') in names))
        links = page.locator('.product-posts a').evaluate_all(
            'links => links.map(link => link.getAttribute("href"))')
        for href in links:
            self.assertTrue((ROOT / href.removeprefix(self.url).split('?')[0]).is_file(), href)
        self.assertCountEqual(page.locator('.product-posts a').evaluate_all('items => items.map(a => a.id)'),
                              [f"post-{post['id']}" for post in posts])
        for width in (320, 768, 1280):
            page.set_viewport_size({'width': width, 'height': 740})
            self.assertTrue(page.evaluate('''() => [document.documentElement,
                document.querySelector('#product-list')].every(
                    el => el.scrollWidth <= el.clientWidth + 1)'''), width)

    def test_directory_product_group_and_legacy_bookmark(self):
        page = self.page
        page.emulate_media(reduced_motion='reduce')
        page.goto(self.url)
        page.locator('.home-nav summary').click()
        menu = page.locator('.outline-links')
        menu.get_by_text('猫骑士').click()
        expect(menu).to_be_hidden()
        expect(page.locator('#product-猫骑士')).to_be_focused()
        expect(page.locator('#product-猫骑士')).to_be_in_viewport()
        page.locator('.home-nav summary').click()
        menu.get_by_text('厨房大逃亡').click()
        expect(page.locator('#post-51')).to_be_visible()
        self.assertEqual(page.locator('#post-51').evaluate(
            'a => new URL(a.href).searchParams.get("product")'), '厨房大逃亡')
        page.go_back()
        expect(page.locator('#product-猫骑士')).to_be_in_viewport()
        expect(page.locator('#product-猫骑士')).to_be_focused()
        page.go_forward()
        expect(page.locator('#product-厨房大逃亡')).to_be_in_viewport()
        expect(page.locator('#product-厨房大逃亡')).to_be_focused()
        page.locator('#post-51').click()
        expect(page.locator('#markdown-content')).to_be_visible()
        page.locator('.side-back').click()
        expect(page.locator('#post-51')).to_be_focused()
        page.goto(self.url + 'products.html#post-33')
        expect(page.locator('#post-33')).to_be_focused()
        self.assertEqual(page.url, self.url + 'index.html#post-33')

    def test_dark_mode_gallery_and_return_position(self):
        page = self.page
        page.emulate_media(color_scheme='dark', reduced_motion='reduce')
        page.goto(self.url)
        expect(page.locator('html')).to_have_css('color-scheme', 'dark')
        target = page.locator('#post-33')
        target.focus()
        expect(target).to_be_in_viewport()
        position = page.evaluate('scrollY')
        target.press('Enter')
        expect(page.locator('#markdown-content')).to_be_visible()
        page.go_back()
        expect(target).to_be_focused()
        self.assertAlmostEqual(position, page.evaluate('scrollY'), delta=2)
        page.locator('.product-gallery button').first.click()
        expect(page.locator('#preview')).to_have_css('color-scheme', 'dark')
        page.keyboard.press('Escape')

    def test_retired_query_and_product_alias(self):
        page = self.page
        page.goto(self.url + 'post53.html?q=兽人')
        expect(page.locator('[rel=next]')).to_have_attribute('href', self.url + 'post52.html')
        page.goto(self.url + 'post33.html?product=最强斗士')
        expect(page.locator('.post-nav')).to_be_visible()
        self.assertEqual(page.locator('.post-nav a').evaluate_all(
            'links => links.map(a => new URL(a.href).searchParams.get("product"))'),
            ['地球防卫队'] * page.locator('.post-nav a').count())

    def test_products_retry(self):
        page = self.page
        fetched = []
        page.on('request', lambda req: fetched.append(req.url))
        page.route('**/products.json', lambda r: r.fulfill(status=503), times=1)
        page.goto(self.url)
        expect(page.locator('#product-count')).to_contain_text('加载失败')
        expect(page.locator('#other-posts h2')).to_have_text('全部手记')
        expect(page.locator('#post-53')).to_be_visible()
        page.locator('#retry-load').click()
        expect(page.locator('.product').first).to_be_visible()
        expect(page.locator('#retry-load')).to_be_hidden()
        expect(page.locator('#post-53')).to_have_count(1)
        self.assertEqual(fetched.count(self.url + 'posts-config.json'), 1)

    def test_products_independent_retry_and_reading_context(self):
        page = self.page
        page.route('**/posts-config.json', lambda route: route.fulfill(status=503), times=1)
        page.goto(self.url)
        expect(page.locator('#product-count')).to_contain_text('相关手记加载失败')
        first = page.locator('.product').first
        expect(first).to_be_visible()
        expect(first.locator('.product-posts')).to_be_hidden()
        page.evaluate('window.firstProduct = document.querySelector(".product")')
        page.locator('#retry-load').click()
        # 首卡可能相关手记不足两条，改取手记充足的产品卡。
        card = page.locator('.product').filter(has_text='地球防卫队').first
        links = card.locator('.product-posts a')
        expect(links.first).to_be_visible()
        self.assertTrue(page.evaluate('firstProduct.isConnected'))
        second = links.nth(1).text_content()
        links.first.click()
        expect(page.locator('[rel=prev]')).to_have_count(0)
        expect(page.locator('[rel=next] strong')).to_have_text(second)
        page.locator('[rel=next]').click()
        expect(page.locator('h1')).to_have_text(second)
        page.get_by_role('link', name='返回博客列表').click()
        expect(links.nth(1)).to_be_focused()

    def test_gallery_keyboard_and_focus(self):
        page = self.page
        page.goto(self.url)
        # 首卡可能没有图集，改取第一条带图集按钮的产品卡。
        card = page.locator('.product').filter(has=page.locator('.product-gallery button')).first
        buttons = card.locator('.product-gallery button')
        buttons.first.press('Enter')
        preview = page.get_by_role('dialog')
        expect(preview).to_be_visible()
        products = json.loads((ROOT / 'products.json').read_text('utf-8'))['products']
        images = next(item['images'] for item in products
                      if item.get('title', item['name']) == card.locator('h2').text_content())
        expect(preview.locator('img')).to_have_attribute('src', images[0]['src'])
        page.keyboard.press('ArrowRight')
        expect(preview.locator('img')).to_have_attribute('src', images[1]['src'])
        page.keyboard.press('Escape')
        expect(preview).to_be_hidden()
        expect(buttons.first).to_be_focused()
        page.keyboard.press('ArrowRight')
        expect(buttons.nth(1)).to_be_focused()

    def test_gallery_preview_swipe_and_fallback(self):
        page = self.page
        page.emulate_media(reduced_motion='reduce')
        requests = []
        page.on('request', lambda request: requests.append(request.url))
        page.goto(self.url)
        thumbs = page.locator('#product-猫骑士').locator('xpath=ancestor::article').locator('.product-gallery img')
        thumbs.first.scroll_into_view_if_needed()
        thumbs.first.evaluate('image => image.decode()')
        base = 'assets/products/catknight/'
        self.assertIn(self.url + base + 'combat.webp', requests)
        self.assertNotIn(self.url + base + 'combat.png', requests)
        thumbs.first.click()
        image = page.locator('#preview img')
        expect(image).to_have_attribute('src', base + 'combat.png')
        page.route('**/catknight/skill.png', lambda route: route.fulfill(status=404))
        for action, x in [('pointerdown', 250), ('pointerup', 60)]:
            image.dispatch_event(action, dict(pointerType='touch', pointerId=8, isPrimary=True, clientX=x, clientY=120))
        expect(image).to_have_attribute('src', base + 'skill.webp')
        expect(page.locator('#preview p')).to_contain_text('原图不可用')
        page.set_viewport_size({'width': 640, 'height': 320})
        expect(page.get_by_role('button', name='关闭')).to_be_in_viewport()
        page.keyboard.press('Escape')
        expect(page.locator('#preview')).to_be_hidden()

    def test_nested_404_can_return_home(self):
        page = self.page
        response = page.goto(self.url + 'missing/nested/page.html')
        self.assertEqual(response.status, 404)
        expect(page.locator('.site-header')).to_have_css('position', 'sticky')
        page.locator('.not-found .button').click()
        expect(page.locator('.product').first).to_be_visible()
        self.assertEqual(page.url, self.url + 'index.html')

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
        for path in ('', 'post21.html'):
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
        expect(page.locator('.site-header .brand')).to_be_visible()
        self.assertEqual(page.locator('.not-found .button').get_attribute('href'), './index.html')


if __name__ == '__main__':
    unittest.main()
