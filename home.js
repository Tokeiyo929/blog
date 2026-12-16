(() => {
    const state = {
        posts: [],
        query: ''
    };

    const listContainer = document.getElementById('post-list');
    const emptyState = document.getElementById('empty-state');
    const resultCount = document.getElementById('result-count');

    function escapeHtml(value) {
        return String(value).replace(/[&<>"']/g, char => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;'
        }[char]));
    }

    function escapeAttribute(value) {
        return escapeHtml(value).replace(/`/g, '&#96;');
    }

    async function loadPosts() {
        try {
            const response = await fetch('posts-config.json', { cache: 'no-store' });
            if (!response.ok) {
                throw new Error('posts-config.json 加载失败');
            }

            const config = await response.json();
            state.posts = Array.isArray(config.posts) ? config.posts : [];
            // 配置表顺序不保证按时间，列表统一按日期倒序（稳定排序，同日保持表内先后）
            state.posts.sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')));
            render();
        } catch (error) {
            console.error(error);
            emptyState.style.display = 'block';
            emptyState.textContent = '文章配置加载失败';
        }
    }

    function render() {
        const filteredPosts = getFilteredPosts();
        resultCount.textContent = state.query
            ? `匹配到 ${filteredPosts.length} 篇文章`
            : `共 ${filteredPosts.length} 篇文章`;
        renderPostList(filteredPosts);
    }

    function getFilteredPosts() {
        return state.posts.filter(post => {
            const haystack = [
                post.title,
                post.category,
                post.date,
                post.project
            ].join(' ').toLowerCase();
            return haystack.includes(state.query);
        });
    }

    function renderPostList(posts) {
        emptyState.style.display = posts.length ? 'none' : 'block';

        listContainer.innerHTML = posts.map(post => `
            <article class="post-card${post.image ? '' : ' no-cover'}">
                <a class="post-card-link" href="${escapeAttribute(post.link || '#')}" aria-label="${escapeAttribute(post.title || '阅读全文')}">
                    ${post.image ? `<img class="post-thumb" src="${escapeAttribute(post.image)}" alt="${escapeAttribute(post.title || '文章封面')}" width="1170" height="780" loading="lazy">` : ''}
                    <div class="post-body">
                        <h3 class="post-title">${escapeHtml(post.title || '无标题')}</h3>
                        <div class="meta-row">
                            ${post.project ? `<span class="project-tag"><i class="fas fa-diagram-project"></i>${escapeHtml(post.project)}</span>` : ''}
                            <span><i class="fas fa-calendar"></i>${escapeHtml(post.date || '')}</span>
                        </div>
                    </div>
                </a>
            </article>
        `).join('');

        // 失效封面降级：图挂了就撤掉缩略图列，卡片转纯文本布局，不留裂图
        listContainer.querySelectorAll('img.post-thumb').forEach(img => {
            const markBroken = () => {
                img.style.display = 'none';
                const card = img.closest('.post-card');
                if (card) {
                    card.classList.add('no-cover');
                }
            };
            if (img.complete && img.naturalWidth === 0) {
                markBroken();
            } else {
                img.addEventListener('error', markBroken, { once: true });
            }
        });
    }

    document.getElementById('search-input').addEventListener('input', event => {
        state.query = event.target.value.trim().toLowerCase();
        render();
    });

    loadPosts();
})();
