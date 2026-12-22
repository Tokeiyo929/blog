import { loadPosts, matchesQuery, pageUrl, postUrl, query } from './catalog.js';
import { restorePosition } from './list-navigation.js';

const input = document.querySelector('#search-input');
const list = document.querySelector('#post-list');
const skeleton = document.querySelector('#skeleton');
const status = document.querySelector('#result-count');
const empty = document.querySelector('#empty-state');
const retry = document.querySelector('#retry-load');
const template = document.querySelector('#row-template');
const productsLink = document.querySelector('.site-nav a[href="./products.html"]');
let groups = [];
let visible = [];
let currentTerm;
let loaded = false;
input.value = query;

function createRow(post) {
    const row = template.content.firstElementChild.cloneNode(true);
    const link = row.querySelector('.row-link');
    row.id = 'post-' + post.id;
    const time = row.querySelector('time');
    time.textContent = post.date || '';
    time.dateTime = post.date || undefined;
    row.querySelector('.row-title').textContent = post.title;
    const tag = row.querySelector('.project-tag');
    if (post.projectTitle) {
        tag.textContent = post.projectTitle;
        // 项目名 chip 点击即按该项目筛选，复用搜索框整条链路。
        tag.addEventListener('click', () => {
            input.value = post.projectTitle;
            search();
            input.focus({ preventScroll: true });
        });
    } else tag.remove();
    return { post, row, link };
}

function filter(term) {
    currentTerm = term;
    productsLink.href = pageUrl('products.html', term);
    if (!loaded) return;
    const matches = matchesQuery(term);
    visible = [];
    for (const group of groups) {
        let count = 0;
        for (const { post, row, link } of group.rows) {
            const hidden = !matches(post);
            row.hidden = hidden;
            if (hidden) continue;
            link.href = postUrl(post, term);
            visible.push(link);
            count++;
        }
        group.container.hidden = count === 0;
    }
    status.textContent = `${term ? '匹配到' : '共'} ${visible.length} 篇文章`;
    empty.hidden = visible.length > 0;
    empty.textContent = '没有找到匹配的文章';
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
    // 清筛选会瞬间展开全部行触发滚动锚定，smooth 动画会被锚定调整打断停在半路。
    window.scrollTo({ top: 0, behavior: 'instant' });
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
        const posts = await loadPosts();
        const byYear = new Map();
        for (const post of posts) {
            const year = (post.date || '未知').slice(0, 4);
            let rowsOfYear = byYear.get(year);
            if (!rowsOfYear) byYear.set(year, rowsOfYear = []);
            rowsOfYear.push(post);
        }
        groups = [...byYear].map(([year, rowsOfYear]) => {
            const section = document.createElement('section');
            section.className = 'year-group';
            const heading = document.createElement('h2');
            heading.className = 'year-heading';
            heading.textContent = year;
            const body = document.createElement('div');
            body.className = 'year-rows';
            const rows = rowsOfYear.map(createRow);
            body.replaceChildren(...rows.map(({ row }) => row));
            section.append(heading, body);
            return { container: section, rows };
        });
        list.replaceChildren(...groups.map(group => group.container));
        loaded = true;
        skeleton.hidden = true;
        // 加载期间输入框未被改动时走 filter，保留 location.hash 供锚点回焦。
        if (input.value.trim() === query) filter(query);
        else search();
        restorePosition(list);
    } catch (error) {
        console.error(error);
        skeleton.hidden = true;
        status.textContent = '文章列表加载失败，请重试。';
        retry.hidden = false;
    }
}

retry.addEventListener('click', init);
init();
