import { groupPosts, loadPosts, loadProducts, postUrl } from './catalog.js';
import { restorePosition } from './list-navigation.js';
import { addGallery } from './gallery.js';
import { setOutline } from './section-nav.js';

const list = document.querySelector('#product-list');
const status = document.querySelector('#product-count');
const empty = document.querySelector('#empty-state');
const retry = document.querySelector('#retry-load');
const template = document.querySelector('#product-template');
const other = document.querySelector('#other-posts');
const otherTitle = other.querySelector('h2');
let catalog;
let articles;

// 保留简短的平台标签，用提示和无障碍名称补充上架状态。
const TAG_LABELS = { wechat: '微信小游戏', douyin: '抖音小游戏', googleplay: 'Google Play' };

function createProduct(product) {
    // 让相对图片和二维码链接在检查来源时就使用本站的文档地址。
    const item = document.importNode(template.content.firstElementChild, true);
    const heading = item.querySelector('.product-name');
    heading.id = 'product-' + product.name;
    heading.textContent = product.title || product.name;
    const icon = item.querySelector('.product-icon');
    if (product.icon) {
        icon.src = product.icon;
        icon.hidden = false;
        icon.addEventListener('error', () => icon.remove(), { once: true });
    }
    const tags = item.querySelector('.product-tags');
    for (const tag of product.tags) {
        const [platform, status] = tag.split(':');
        const planned = status === '0';
        const span = document.createElement('span');
        span.className = 'product-tag';
        span.classList.add(planned ? 'product-tag-planned' : 'product-tag-live');
        span.textContent = TAG_LABELS[platform] ?? platform;
        span.title = planned ? '计划上架' : '已上架';
        span.setAttribute('role', 'img');
        span.setAttribute('aria-label', span.textContent + '，' + span.title);
        tags.append(span);
    }
    const start = item.querySelector('.product-start');
    if (product.start) {
        start.textContent = product.start;
        start.dateTime = product.start;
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
    for (const [qr, path] of [
        [item.querySelector('.product-qr.wechat'), product.qr],
        [item.querySelector('.product-qr.douyin'), product.douyin_qr],
    ]) {
        if (!path) continue;
        qr.href = path;
        if (qr.origin === location.origin && /^https?:$/.test(qr.protocol)) {
            qr.querySelector('img').src = path;
            qr.hidden = false;
        }
    }
    const note = item.querySelector('.product-note');
    if (product.note) {
        note.textContent = product.note;
        note.hidden = false;
    }
    for (const unused of item.querySelectorAll('[hidden]:not(.product-posts)')) unused.remove();
    return item;
}

function showPosts(section, posts = [], product) {
    const ul = section.querySelector('ul');
    ul.replaceChildren(...posts.map(post => {
        const li = document.createElement('li');
        const link = document.createElement('a');
        link.id = 'post-' + post.id;
        link.href = postUrl(post, product);
        link.textContent = !product && post.project ? post.project + ' · ' + post.title : post.title;
        const time = document.createElement('time');
        time.textContent = post.date || '';
        li.append(link, time);
        return li;
    }));
    section.hidden = !posts.length;
}

async function showProducts() {
    const data = await loadProducts();
    list.replaceChildren(...data.products.map(createProduct));
    catalog = data;
    empty.hidden = data.products.length > 0;
    empty.textContent = '暂无产品';
}

async function init() {
    retry.hidden = true;
    status.textContent = catalog ? '正在加载相关手记…' : '正在加载产品…';
    // 两份配置可独立失败。保留已成功加载的部分，重试时不重建图集。
    const pending = [];
    if (!catalog) pending.push(showProducts());
    if (!articles) pending.push(loadPosts().then(data => { articles = data.posts; }));
    for (const result of await Promise.allSettled(pending)) {
        if (result.status === 'rejected') console.warn(result.reason);
    }
    const headings = [...list.querySelectorAll('.product-name')];
    if (articles) {
        const groups = groupPosts(articles, catalog?.names ?? new Map());
        catalog?.products.forEach((product, i) => {
            showPosts(list.children[i].querySelector('.product-posts'), groups.get(product.name), product.name);
        });
        otherTitle.textContent = catalog ? '其他手记' : '全部手记';
        showPosts(other, groups.get(''));
        if (!other.hidden) headings.push(otherTitle);
    }
    setOutline(headings);
    status.textContent = catalog ? `共 ${catalog.products.length} 款产品` : '产品加载失败，请重试。';
    if (catalog && !articles) status.textContent += '，相关手记加载失败。';
    retry.hidden = Boolean(catalog && articles);
    restorePosition(document.querySelector('#products'));
}

retry.addEventListener('click', init);
init();
