// 按当前页面所在目录生成链接，兼容本地和 GitHub Pages 子路径。
export function postUrl(post, product) {
    const url = new URL(`post${post.id}.html`, document.baseURI);
    if (product) url.searchParams.set('product', product);
    return url;
}

async function loadConfig(file, key) {
    const response = await fetch(file, { cache: 'no-cache', signal: AbortSignal.timeout?.(12000) });
    if (!response.ok) throw new Error(`${key} 加载失败（HTTP ${response.status}）`);
    const data = await response.json();
    if (!Array.isArray(data?.[key])) throw new Error(`${key} 格式错误`);
    return data;
}

export async function loadPosts() {
    const { posts, projects = [] } = await loadConfig('posts-config.json', 'posts');
    const seen = new Set();
    for (const post of posts) {
        if (!Number.isSafeInteger(post?.id) || post.id < 1 || seen.has(post.id) ||
            typeof post.title !== 'string' || !post.title.trim()) {
            throw new Error('文章编号或标题无效');
        }
        seen.add(post.id);
    }
    // 发布工具已按日期和编号倒序排列。所有页面与 RSS 共用此顺序。
    return { posts, projects };
}

function productNames(products) {
    const names = new Map();
    for (const product of products) {
        if (!Array.isArray(product?.aliases ?? [])) throw new Error('产品别名格式无效');
        for (const name of [product.name, ...(product.aliases || [])]) {
            if (typeof name !== 'string' || !name.trim() || names.has(name)) {
                throw new Error('产品名称或别名无效或重复');
            }
            names.set(name, product.name);
        }
    }
    return names;
}

export async function loadProducts() {
    const { products } = await loadConfig('products.json', 'products');
    const names = productNames(products);
    for (const product of products) {
        if (!Array.isArray(product.tags) || product.tags.some(tag => typeof tag !== 'string' || !/^[^:]+:[01]$/.test(tag)) ||
            !Array.isArray(product.images ?? []) || product.images?.some(image => !image?.src) ||
            (product.start && !/^\d{4}-(0[1-9]|1[0-2])$/.test(product.start))) {
            throw new Error(`${product.name} 的产品条目无效`);
        }
    }
    products.sort((a, b) => (b.start ?? '').localeCompare(a.start ?? ''));
    return { products, names };
}

// 只分组一次，未登记产品的文章归入空键，避免从首页消失。
export function groupPosts(posts, names) {
    const groups = new Map();
    for (const post of posts) {
        const key = names.get(post.project) || '';
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(post);
    }
    return groups;
}

export async function readingList(id) {
    const { posts, projects } = await loadPosts();
    const requested = new URLSearchParams(location.search).get('product');
    if (requested) {
        const names = productNames(projects);
        const product = names.get(requested);
        const related = product && groupPosts(posts, names).get(product);
        if (related?.some(post => post.id === id)) return { posts: related, product };
    }
    return { posts };
}
