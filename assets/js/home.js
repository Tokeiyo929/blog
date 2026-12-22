import { loadPosts, matchesQuery, pageUrl, postUrl, query } from './catalog.js';
import { restorePosition } from './list-navigation.js';

const input = document.querySelector('#search-input');
const list = document.querySelector('#post-list');
const status = document.querySelector('#result-count');
const empty = document.querySelector('#empty-state');
const retry = document.querySelector('#retry-load');
const template = document.querySelector('#card-template');
const productsLink = document.querySelector('.site-nav a[href="./products.html"]');
let cards = [];
let visible = [];
let currentTerm;
input.value = query;

function createCard(post) {
    const card = template.content.firstElementChild.cloneNode(true);
    const link = card.querySelector('a');
    card.id = 'post-' + post.id;
    card.querySelector('h2').textContent = post.title;
    card.querySelector('time').textContent = post.date || '';
    const project = card.querySelector('.project-tag');
    if (post.projectTitle) project.textContent = post.projectTitle;
    else project.remove();

    if (post.image) {
        const image = new Image();
        image.alt = '';
        image.loading = 'lazy';
        image.className = 'post-thumb';
        image.decoding = 'async';
        image.addEventListener('error', () => {
            if (image.getAttribute('src') !== post.image) image.src = post.image;
            else image.remove();
        });
        image.src = post.thumbnail || post.image;
        link.prepend(image);
    }
    return { post, card, link };
}

function filter(term) {
    currentTerm = term;
    productsLink.href = pageUrl('products.html', term);
    const matches = matchesQuery(term);
    visible = [];
    for (const { post, card, link } of cards) {
        const hidden = !matches(post);
        if (card.hidden !== hidden) card.hidden = hidden;
        if (hidden) continue;
        link.href = postUrl(post, term);
        visible.push(link);
    }
    status.textContent = `${term ? '匹配到' : '共'} ${visible.length} 篇文章`;
    empty.hidden = visible.length > 0;
    empty.textContent = cards.length ? '没有找到匹配的文章' : '暂无文章';
}

function search() {
    const term = input.value.trim();
    if (term === currentTerm && !location.hash) return;
    filter(term);
    const url = new URL(location.href);
    url.hash = '';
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

async function init() {
    retry.hidden = true;
    status.textContent = '正在加载文章…';
    try {
        cards = (await loadPosts()).map(createCard);
        filter(query);
        list.replaceChildren(...cards.map(({ card }) => card));
        input.disabled = false;
        restorePosition(list);
    } catch (error) {
        console.error(error);
        status.textContent = '文章列表加载失败，请重试。';
        retry.hidden = false;
    }
}

retry.addEventListener('click', init);
init();
