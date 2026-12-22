import json
import os
import unittest
import xml.etree.ElementTree as ET
from contextlib import chdir, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import create_post as blog

SM_NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}'


class PublishTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(chdir(temp.name))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(os.environ, {'BLOG_PUSH_SCRIPT': ''}))

    def test_number_survives_rename_and_rebuild(self):
        source = Path('post42.md')
        source.write_text('---\ntitle: A & B\ndate: 2024年2月3日\nproject: X\n---\n正文', 'utf-8')
        blog.publish(source.resolve())
        self.assertIn('A &amp; B', Path('post42.html').read_text('utf-8'))
        source.write_text('---\ntitle: 新标题\n---\n正文', 'utf-8')
        blog.publish(source)
        post, = blog.load_posts_config()['posts']
        self.assertEqual((post['id'], post['title'], post['date'], post['project']),
                         (42, '新标题', '2024-02-03', 'X'))
        page = Path('post42.html')
        expected = page.read_bytes()
        page.unlink()
        blog.rebuild()
        self.assertEqual(page.read_bytes(), expected)

    def test_import_preserves_orphan_and_cancel_does_not_duplicate(self):
        Path('post5.md').write_text('保留', 'utf-8')
        source = Path('draft.md')
        source.write_text('# 标题\n正文', 'utf-8')
        blog.publish(source)
        self.assertEqual(Path('post5.md').read_text('utf-8'), '保留')
        self.assertTrue(Path('post6.html').is_file())
        source.write_text('# 标题\n第二版', 'utf-8')
        with patch('builtins.input', return_value='n'):
            blog.publish(source)
        self.assertEqual(Path('post6.md').read_text('utf-8'), '# 标题\n正文')
        self.assertFalse(Path('post7.md').exists())

    def test_bad_or_missing_source_does_not_prune_catalog(self):
        Path('post1.md').write_text('# 第一篇', 'utf-8')
        blog.rebuild()
        expected = blog.CONFIG.read_bytes()
        Path('post2.md').write_text('---\ndate: invalid\n---\nbody', 'utf-8')
        with self.assertRaises(ValueError):
            blog.rebuild()
        Path('post1.md').unlink()
        with self.assertRaisesRegex(ValueError, '缺少 Markdown'):
            blog.rebuild()
        self.assertEqual(blog.CONFIG.read_bytes(), expected)

    def test_duplicate_id_rejected(self):
        blog.CONFIG.write_text(json.dumps({'posts': [{'id': 3}, {'id': 3}]}))
        with self.assertRaisesRegex(ValueError, '重复'):
            blog.load_posts_config()

    def test_project_index_and_aliases(self):
        project = {'name': 'rg', 'title': 'Run! Goddess', 'aliases': ['old-rg']}
        blog.PRODUCTS.write_text(json.dumps({'products': [{**project, 'images': []}]}))
        source = Path('post1.md')
        source.write_text('---\nproject: old-rg\n---\n正文', 'utf-8')
        blog.publish(source)
        config = blog.load_posts_config()
        self.assertEqual(config['projects'], [project])
        self.assertEqual(config['posts'][0]['project'], 'old-rg')
        blog.PRODUCTS.write_text(json.dumps({'products': [project, {'name': 'old-rg'}]}))
        with self.assertRaisesRegex(ValueError, '别名'):
            blog.rebuild()
        self.assertEqual(blog.load_posts_config(), config)

    def test_auto_id_never_reuses_deleted_page(self):
        Path('post42.md').write_text('正文', 'utf-8')
        blog.rebuild()
        with patch('builtins.input', side_effect=['42', 'y']):
            blog.delete_post(blog.load_posts_config())
        Path('draft.md').write_text('另一个主题', 'utf-8')
        blog.publish(Path('draft.md'))
        self.assertFalse(Path('post42.html').exists())
        self.assertTrue(Path('post43.html').exists())

    def test_id_must_be_representable_in_browser(self):
        with self.assertRaisesRegex(ValueError, '编号'):
            blog.build_post(Path('draft.md'), 2**53)

    def test_catalog_sorted_and_link_free(self):
        Path('post5.md').write_text('---\ntitle: 旧的\ndate: 2024-01-01\n---\n正文', 'utf-8')
        blog.publish(Path('post5.md'))
        Path('post6.md').write_text('---\ntitle: 新的\ndate: 2024-06-01\n---\n正文', 'utf-8')
        blog.publish(Path('post6.md'))
        Path('post7.md').write_text('---\ntitle: 今天\n---\n正文', 'utf-8')
        blog.publish(Path('post7.md'))
        config = blog.load_posts_config()
        self.assertEqual([post['id'] for post in config['posts']], [7, 6, 5])
        self.assertNotIn('link', config['posts'][0])
        blog.rebuild()
        config = blog.load_posts_config()
        self.assertEqual([post['id'] for post in config['posts']], [7, 6, 5])

    def test_rss_tracks_every_write(self):
        Path('post1.md').write_text('---\ntitle: A\n---\n第一段\n\n![图](x.png)', 'utf-8')
        blog.publish(Path('post1.md'))
        rss = blog.RSS.read_text('utf-8')
        self.assertIn('<title>A</title>', rss)
        self.assertIn(f'<link>{blog.SITE_URL}post1.html</link>', rss)
        self.assertIn('<description>第一段</description>', rss)
        sitemap = blog.SITEMAP.read_text('utf-8')
        self.assertIn('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">', sitemap)
        self.assertIn(f'<loc>{blog.SITE_URL}</loc>', sitemap)
        self.assertIn(f'<loc>{blog.SITE_URL}post1.html</loc>', sitemap)
        Path('post2.md').write_text('---\ntitle: C & D\n---\n新文章', 'utf-8')
        blog.publish(Path('post2.md'))
        rss = blog.RSS.read_text('utf-8')
        self.assertEqual(rss.count('<item>'), 2)
        self.assertIn('<title>C &amp; D</title>', rss)
        blog.RSS.unlink()
        blog.SITEMAP.unlink()
        blog.rebuild()
        self.assertEqual(rss.count('<item>'), blog.RSS.read_text('utf-8').count('<item>'))
        self.assertEqual(len(ET.parse(blog.SITEMAP).findall(f'{SM_NS}url')), 3)
        with patch('builtins.input', side_effect=['2', 'y']):
            blog.delete_post(blog.load_posts_config())
        items = ET.parse(blog.RSS).findall('channel/item')
        self.assertEqual([item.findtext('title') for item in items], ['A'])
        urls = ET.parse(blog.SITEMAP).findall(f'{SM_NS}url')
        self.assertEqual([url.findtext(f'{SM_NS}loc') for url in urls],
                         [blog.SITE_URL, f'{blog.SITE_URL}post1.html'])
        with patch('builtins.input', side_effect=['1', 'y']):
            blog.delete_post(blog.load_posts_config())
        self.assertEqual(ET.parse(blog.RSS).findall('channel/item'), [])
        urls = ET.parse(blog.SITEMAP).findall(f'{SM_NS}url')
        self.assertEqual(len(urls), 1)
        self.assertEqual(urls[0].findtext(f'{SM_NS}lastmod'), None)

    def test_rebuild_reads_each_source_once_and_skips_fenced_examples(self):
        for i, fence in enumerate(('~~~', '```'), start=1):
            Path(f'post{i}.md').write_text(
                f'{fence}js\nlet x;\n\nexample\n{fence}\n\n![图](x.png)\n\n摘要 & 正文', 'utf-8')
        with patch.object(blog, 'parse_source', wraps=blog.parse_source) as parse:
            blog.rebuild()
        self.assertEqual(parse.call_count, 2)
        items = ET.parse(blog.RSS).findall('channel/item')
        self.assertEqual([item.findtext('description') for item in items], ['摘要 & 正文'] * 2)

    def test_failure_before_publish_keeps_feed_and_catalog(self):
        Path('post1.md').write_text('旧文章', 'utf-8')
        blog.rebuild()
        before = (blog.CONFIG.read_bytes(), blog.RSS.read_bytes(), blog.SITEMAP.read_bytes())
        Path('post1.md').unlink()
        Path('draft.md').write_text('新文章', 'utf-8')
        with self.assertRaises(FileNotFoundError):
            blog.publish(Path('draft.md'))
        self.assertEqual(before, (blog.CONFIG.read_bytes(), blog.RSS.read_bytes(),
                                  blog.SITEMAP.read_bytes()))
        self.assertFalse(Path('post2.md').exists())
        self.assertFalse(Path('post2.html').exists())

    def test_html_cannot_replace_markdown(self):
        Path('post1.md').write_text('正文', 'utf-8')
        blog.rebuild()
        with self.assertRaisesRegex(ValueError, 'Markdown'):
            blog.publish(Path('post1.html'))
        self.assertEqual(Path('post1.md').read_text('utf-8'), '正文')

    def test_site_outputs_match_template_and_sources(self):
        with chdir(blog.ROOT):
            config = blog.load_posts_config()
            self.assertEqual(config['projects'], blog.project_index())
            posts = config['posts']
            ids = {post['id'] for post in posts}
            for ext in ('html', 'md'):
                self.assertEqual(ids, {blog.post_id(p) for p in Path('.').glob('post*.' + ext)})
            for post in posts:
                number = post['id']
                with self.subTest(number=number):
                    self.assertEqual(post, blog.build_post(Path(f'post{number}.md'), number, post))
                    body = blog.parse_source(Path(f'post{number}.md'))[1]
                    self.assertEqual(Path(f'post{number}.html').read_text('utf-8'),
                                     blog.render_page(post, body).decode())
                    if 'image' in post:
                        self.assertTrue(Path(post['image']).is_file())
                    self.assertNotIn('link', post)
                    self.assertNotIn('thumbnail', post)
            self.assertEqual(blog.RSS.read_text('utf-8'), blog.render_rss(posts).decode())
