import { loadPosts, loadProducts, postUrl, relatedPosts } from './catalog.js';
import { restorePosition } from './list-navigation.js';
import { addGallery } from './gallery.js';

const list = document.querySelector('#product-list');
const status = document.querySelector('#product-count');
const empty = document.querySelector('#empty-state');
const retry = document.querySelector('#retry-load');
const template = document.querySelector('#product-template');
let products;

// 产品标签是「平台:状态」编码：1=已上架，0=计划上架未上架；站上转回可读文案。
const TAG_LABELS = { wechat: '微信小游戏', douyin: '抖音小游戏', googleplay: 'Google Play' };
function tagLabel(tag) {
    const [platform, state] = tag.split(':');
    const label = TAG_LABELS[platform] ?? platform;
    return state === '0' ? `${label}（计划）` : label;
}

function createProduct(product) {
    const item = template.content.firstElementChild.cloneNode(true);
    item.querySelector('.product-name').textContent = product.title || product.name;
    const icon = item.querySelector('.product-icon');
    if (product.icon) {
        icon.src = product.icon;
        icon.hidden = false;
        icon.addEventListener('error', () => icon.remove(), { once: true });
    }
    const tags = item.querySelector('.product-tags');
    for (const tag of product.tags) {
        const span = document.createElement('span');
        span.className = 'product-tag';
        span.classList.add(tag.endsWith(':0') ? 'product-tag-planned' : 'product-tag-live');
        span.textContent = tagLabel(tag);
        tags.append(span);
    }
    const start = item.querySelector('.product-start');
    if (product.start) {
        start.textContent = product.startNote ? `${product.start}（${product.startNote}）` : `${product.start} 立项`;
        start.hidden = false;
    }
    item.querySelector('.product-intro').textContent = product.intro;
    if (product.images?.length) addGallery(item.querySelector('.product-gallery'), product.images);

    const link = item.querySelector('.product-link');
    if (product.link && /^https?:\/\//i.test(product.link)) {
        link.href = product.link;
        if (link.host) {
            link.textContent = link.hostname === 'play.google.com' ? 'Google Play' : link.host;
            link.hidden = false;
        }
    }
    const qr = item.querySelector('.product-qr');
    if (product.qr && new URL(product.qr, document.baseURI).origin === location.origin) {
        qr.href = product.qr;
        qr.querySelector('img').src = product.qr;
        qr.hidden = false;
    }
    const note = item.querySelector('.product-note');
    if (product.note) {
        note.textContent = product.note;
        note.hidden = false;
    }
    for (const unused of item.querySelectorAll('[hidden]:not(.product-posts)')) unused.remove();
    return item;
}

function showRelated(item, product, posts) {
    const section = item.querySelector('.product-posts');
    const ul = section.querySelector('ul');
    for (const post of relatedPosts(posts, product)) {
        const li = document.createElement('li');
        const link = document.createElement('a');
        link.id = 'post-' + post.id;
        link.href = postUrl(post, '', product.name);
        link.textContent = post.title;
        const time = document.createElement('time');
        time.textContent = post.date || '';
        li.append(link, time);
        ul.append(li);
    }
    section.hidden = !ul.childElementCount;
}

async function init() {
    retry.hidden = true;
    status.textContent = products ? '正在加载相关手记…' : '正在加载产品…';
    // 文章目录故障时仍可查看产品，重试仅补全缺失的数据。
    const posts = loadPosts().catch(error => {
        console.warn(error);
        return null;
    });
    if (!products) {
        try {
            const data = await loadProducts();
            list.replaceChildren(...data.map(createProduct));
            products = data;
            empty.hidden = products.length > 0;
            empty.textContent = '暂无产品';
        } catch (error) {
            console.error(error);
            status.textContent = '产品加载失败，请重试。';
            retry.hidden = false;
            return;
        }
    }
    status.textContent = `共 ${products.length} 款产品`;
    const articles = await posts;
    if (articles) {
        products.forEach((product, i) => showRelated(list.children[i], product, articles));
        restorePosition(list);
    } else {
        status.textContent += '，相关手记加载失败。';
        retry.hidden = false;
    }
}

retry.addEventListener('click', init);
init();
