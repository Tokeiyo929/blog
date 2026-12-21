import { loadPosts, matches, pageUrl, query } from './catalog.js';

const input = document.querySelector('#search-input');
const list = document.querySelector('#post-list');
const status = document.querySelector('#result-count');
const empty = document.querySelector('#empty-state');
const retry = document.querySelector('#retry-load');
const template = document.querySelector('#card-template');
let cards = [];
let visible = [];
input.value = query;

function createCard(post) {
    const card = template.content.firstElementChild.cloneNode(true);
    const link = card.querySelector('a');
    card.id = 'post-' + post.id;
    card.querySelector('h2').textContent = post.title;
    card.querySelector('time').textContent = post.date || '';
    const project = card.querySelector('.project-tag');
    if (post.project) project.textContent = post.project;
    else project.remove();

    if (post.image) {
        const image = new Image();
        image.alt = '';
        image.loading = 'lazy';
        image.className = 'post-thumb';
        image.addEventListener('error', () => image.remove(), { once: true });
        image.src = post.image;
        link.prepend(image);
    }
    return { post, card, link };
}

function filter() {
    const term = input.value.trim();
    visible = [];
    for (const { post, card, link } of cards) {
        card.hidden = !matches(post, term);
        if (card.hidden) continue;
        link.href = pageUrl(`post${post.id}.html`, term);
        visible.push(link);
    }
    status.textContent = `${term ? '匹配到' : '共'} ${visible.length} 篇文章`;
    empty.hidden = visible.length > 0;
    empty.textContent = cards.length ? '没有找到匹配的文章' : '暂无文章';
}

function search() {
    filter();
    const url = new URL(location.href);
    url.hash = '';
    const term = input.value.trim();
    if (term) url.searchParams.set('q', term);
    else url.searchParams.delete('q');
    history.replaceState(null, '', url);
    window.scrollTo(0, 0);
}

input.addEventListener('input', event => {
    if (!event.isComposing) search();
});
input.addEventListener('compositionend', search);

document.addEventListener('keydown', event => {
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    const index = visible.indexOf(event.target);
    if (event.target !== input && index < 0) return;
    if (event.key === 'Escape') {
        input.value = '';
        search();
        input.focus();
    } else if (event.key === 'ArrowDown') {
        visible[Math.min(index + 1, visible.length - 1)]?.focus();
    } else if (event.key === 'ArrowUp') {
        (index > 0 ? visible[index - 1] : input).focus();
    } else if (event.key === 'Enter' && event.target === input) {
        visible[0]?.click();
    } else return;
    event.preventDefault();
});

window.addEventListener('pagehide', () => {
    history.replaceState({ scrollY: window.scrollY }, '');
});

async function init() {
    retry.hidden = true;
    status.textContent = '正在加载文章…';
    try {
        cards = (await loadPosts()).map(createCard);
        filter();
        list.replaceChildren(...cards.map(({ card }) => card));
        input.disabled = false;
        const target = document.getElementById(location.hash.slice(1));
        if (history.state?.scrollY != null) window.scrollTo(0, history.state.scrollY);
        else if (target?.matches('.post-card:not([hidden])')) {
            target.scrollIntoView({ block: 'center' });
            target.querySelector('a').focus({ preventScroll: true });
        }
    } catch (error) {
        console.error(error);
        status.textContent = '文章列表加载失败，请重试。';
        retry.hidden = false;
    }
}

retry.addEventListener('click', init);
init();
