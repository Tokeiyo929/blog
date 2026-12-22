// 公开链接留给订阅者。站内链接按文档所在目录解析，兼容子路径部署。
const params = new URLSearchParams(location.search);
export const query = params.get('q')?.trim() || '';
export const productName = params.get('product') || '';

export function pageUrl(file, term = '', product = '') {
    const url = new URL(file, document.baseURI);
    if (term) url.searchParams.set('q', term);
    if (product) url.searchParams.set('product', product);
    return url;
}

export function postUrl(post, term, product) {
    return pageUrl(`post${post.id}.html`, term, product);
}

async function loadConfig(file, key) {
    const response = await fetch(file, { cache: 'no-cache' });
    if (!response.ok) throw new Error(`${key} 加载失败（HTTP ${response.status}）`);
    const data = await response.json();
    if (!Array.isArray(data?.[key])) throw new Error(`${key} 格式错误`);
    return data;
}

const normalize = value => value.normalize('NFKC').toLowerCase();
const projectNames = product => [product.name, ...(product.aliases || [])];

export async function loadPosts() {
    const { posts, projects = [] } = await loadConfig('posts-config.json', 'posts');
    const byName = new Map();
    for (const project of projects) {
        for (const name of projectNames(project)) byName.set(name, project);
    }
    const seen = new Set();
    for (const post of posts) {
        if (!Number.isSafeInteger(post?.id) || post.id < 1 || seen.has(post.id) ||
            typeof post.title !== 'string' || !post.title.trim()) {
            throw new Error('文章编号或标题无效');
        }
        seen.add(post.id);
        const project = byName.get(post.project);
        post.product = project?.name;
        post.projectTitle = project?.title || project?.name || post.project;
        const names = project ? projectNames(project) : [];
        post.searchText = normalize([post.title, post.category, post.date, post.projectTitle, ...names].join(' '));
    }
    return posts.sort((a, b) => String(b.date || '').localeCompare(a.date || ''));
}

function matchesQuery(term) {
    const words = normalize(term).split(/\s+/);
    return post => words.every(word => post.searchText.includes(word));
}

export async function loadProducts() {
    const { products } = await loadConfig('products.json', 'products');
    const names = new Set();
    for (const product of products) {
        if (!product?.name?.trim() || !Array.isArray(product.tags) ||
            !Array.isArray(product.aliases ?? []) || !Array.isArray(product.images ?? []) ||
            product.images?.some(image => !image?.src)) {
            throw new Error('产品条目无效');
        }
        for (const name of projectNames(product)) {
            if (typeof name !== 'string' || !name.trim() || names.has(name)) {
                throw new Error('产品名称或别名无效或重复');
            }
            names.add(name);
        }
    }
    // 产品按立项起点从新到老排（start 缺失排最后），同起点保持文件顺序。
    return products.sort((a, b) => (b.start ?? '').localeCompare(a.start ?? ''));
}

export function relatedPosts(posts, product) {
    const names = new Set(projectNames(product));
    return posts.filter(post => names.has(post.project));
}

export async function readingList(id) {
    const all = await loadPosts();
    if (productName) {
        const posts = all.filter(post => post.product === productName);
        if (posts.some(post => post.id === id)) return { posts, term: query, product: productName };
    }
    // 过期的筛选条件不应导致前后篇导航和返回定位失效。
    if (query) {
        const posts = all.filter(matchesQuery(query));
        if (posts.some(post => post.id === id)) return { posts, term: query };
    }
    return { posts: all, term: '' };
}
