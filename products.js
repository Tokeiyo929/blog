import { loadPosts, pageUrl } from './catalog.js';

const list = document.querySelector('#product-list');
const status = document.querySelector('#product-count');
const empty = document.querySelector('#empty-state');
const retry = document.querySelector('#retry-load');
const template = document.querySelector('#product-template');

async function loadProducts() {
    const response = await fetch('products.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error(`产品配置加载失败（HTTP ${response.status}）`);
    const { products } = await response.json();
    if (!Array.isArray(products)) throw new Error('产品配置格式错误');
    for (const product of products) {
        if (!product.name?.trim() || !Array.isArray(product.tags)) throw new Error('产品条目无效');
    }
    return products;
}

function createProduct(product, posts) {
    const names = [product.name, ...(product.aliases || [])];
    const item = template.content.firstElementChild.cloneNode(true);
    item.querySelector('.product-name').textContent = product.name;
    const tags = item.querySelector('.product-tags');
    for (const tag of product.tags) {
        const span = document.createElement('span');
        span.className = 'product-tag';
        span.textContent = tag;
        tags.append(span);
    }
    item.querySelector('.product-intro').textContent = product.intro;
    const note = item.querySelector('.product-note');
    if (product.note) note.textContent = product.note;
    else note.remove();

    const ul = item.querySelector('ul');
    for (const post of posts) {
        if (!names.includes(post.project)) continue;
        const li = document.createElement('li');
        const link = document.createElement('a');
        link.href = pageUrl(`post${post.id}.html`);
        link.textContent = post.title;
        const time = document.createElement('time');
        time.textContent = post.date || '';
        li.append(link, time);
        ul.append(li);
    }
    return item;
}

async function init() {
    retry.hidden = true;
    status.textContent = '正在加载产品…';
    try {
        const [products, posts] = await Promise.all([loadProducts(), loadPosts()]);
        const items = products.map(product => createProduct(product, posts));
        list.replaceChildren(...items);
        status.textContent = `共 ${items.length} 款产品`;
        empty.hidden = items.length > 0;
        empty.textContent = '暂无产品';
    } catch (error) {
        console.error(error);
        status.textContent = '产品加载失败，请重试。';
        retry.hidden = false;
    }
}

retry.addEventListener('click', init);
init();
