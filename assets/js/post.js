import { pageUrl, postUrl, productName, query, readingList } from './catalog.js';
import { prepareCode } from './code.js';
import { buildOutline, restoreReadingPosition } from './reading.js';

const loading = document.querySelector('#loading');
const errorBox = document.querySelector('#error-container');
const content = document.querySelector('#markdown-content');
const retry = document.querySelector('#retry-load');
const mdFile = document.body.dataset.markdown;
const id = Number(mdFile.match(/^post(\d+)\.md$/)?.[1]);
const back = document.querySelector('.side-back');

function setBackLink(term, product) {
    back.href = pageUrl(product ? 'products.html' : 'index.html', term) + '#post-' + id;
    back.textContent = product ? '← 返回产品' : '← 返回列表';
    back.setAttribute('aria-label', product ? '返回产品列表' : '返回博客列表');
}

async function addPostNav() {
    const { posts, term, product } = await readingList(id);
    setBackLink(term, product);
    const index = posts.findIndex(post => post.id === id);
    if (index < 0) return;
    const nav = document.querySelector('.post-nav');
    for (const offset of [-1, 1]) {
        const post = posts[index + offset];
        if (!post) continue;
        const link = document.createElement('a');
        link.rel = offset < 0 ? 'prev' : 'next';
        link.href = postUrl(post, term, product);
        link.className = 'post-nav-link';
        const label = document.createElement('small');
        label.textContent = offset < 0 ? '上一篇' : '下一篇';
        const title = document.createElement('strong');
        title.textContent = post.title;
        link.append(label, title);
        nav.append(link);
    }
    nav.hidden = !nav.childElementCount;
}

function renderMarkdown(markdown) {
    const html = marked.parse(markdown, { breaks: true, gfm: true });
    const fragment = DOMPurify.sanitize(html, { RETURN_DOM_FRAGMENT: true });
    // 页面标题已经是 h1，按正文实际最高级别调整，避免跳过 h2。
    if (fragment.querySelector('h1')) {
        for (const heading of fragment.querySelectorAll('h1,h2,h3,h4,h5')) {
            const next = document.createElement('h' + (Number(heading.tagName[1]) + 1));
            if (heading.id) next.id = heading.id;
            next.append(...heading.childNodes);
            heading.replaceWith(next);
        }
    }
    buildOutline(fragment);
    for (const img of fragment.querySelectorAll('img')) {
        img.loading = 'lazy';
        img.decoding = 'async';
        img.addEventListener('error', () => { img.alt ||= '图片加载失败'; }, { once: true });
    }
    const words = fragment.textContent.match(/[\u4e00-\u9fff]|[A-Za-z0-9_]+/g);
    const minutes = Math.max(1, Math.ceil((words?.length || 0) / 400));
    document.querySelector('#reading-time').textContent = `约 ${minutes} 分钟`;
    content.replaceChildren(fragment);
}

async function loadMarkdown(fresh = false) {
    loading.hidden = false;
    errorBox.hidden = true;
    try {
        if (!window.marked || !window.DOMPurify) throw new Error('文章解析组件加载失败');
        const url = new URL(mdFile, document.baseURI);
        // 仅重试时绕过 GitHub Pages 可能缓存的 404。
        if (fresh) url.searchParams.set('v', Date.now());
        const response = await fetch(url, { cache: 'no-cache' });
        if (!response.ok) throw new Error(`文章加载失败（HTTP ${response.status}）`);
        const markdown = (await response.text()).replace(
            /^\uFEFF?---[ \t]*\r?\n(?:[A-Za-z_][\w-]*[ \t]*:[^\r\n]*\r?\n)+---[ \t]*(?:\r?\n|$)/, ''
        );
        if (!markdown.trim()) throw new Error('文章内容为空');
        renderMarkdown(markdown);
    } catch (error) {
        document.querySelector('#error-message').textContent = error.message;
        errorBox.hidden = false;
        return;
    } finally {
        loading.hidden = true;
    }

    content.hidden = false;
    // 正文可先阅读。Prism 会重建代码节点，批注必须在它完成之后恢复。
    const annotations = import('./annotate.js').catch(error => {
        console.warn('批注不可用', error);
        return null;
    });
    await prepareCode(content).catch(error => console.warn('使用纯文本代码', error));
    restoreReadingPosition(content);
    (await annotations)?.initAnnotations(content);
}

retry.addEventListener('click', () => {
    if (!window.marked || !window.DOMPurify) location.reload();
    else loadMarkdown(true);
});
setBackLink(query, productName);
loadMarkdown();
addPostNav().catch(error => console.warn('相邻文章不可用', error));
