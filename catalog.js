// 公开链接保留在配置中供外部订阅使用，站内跳转跟随当前部署目录。
export async function loadPosts() {
    const response = await fetch('posts-config.json', { cache: 'no-cache' });
    if (!response.ok) throw new Error(`文章列表加载失败（HTTP ${response.status}）`);
    const { posts } = await response.json();
    const seen = new Set();
    if (!Array.isArray(posts)) throw new Error('文章列表格式错误');
    for (const post of posts) {
        if (!Number.isSafeInteger(post?.id) || post.id < 1 || seen.has(post.id) ||
            typeof post.title !== 'string' || !post.title.trim()) {
            throw new Error('文章编号或标题无效');
        }
        seen.add(post.id);
        post.searchText = [post.title, post.category, post.date, post.project].join(' ').toLowerCase();
    }
    return posts.sort((a, b) => String(b.date || '').localeCompare(a.date || ''));
}

export const query = new URLSearchParams(location.search).get('q')?.trim() || '';

export function matches(post, term) {
    return post.searchText.includes(term.toLowerCase());
}

export function pageUrl(file, term) {
    const url = new URL(file, document.baseURI);
    if (term) url.searchParams.set('q', term);
    return url;
}
