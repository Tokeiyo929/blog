const outline = document.querySelector('.outline');
const links = outline.querySelector('.outline-links');
const summary = outline.querySelector('summary');

export function buildOutline(fragment) {
    const sections = [];
    const used = new Set(Array.from(fragment.querySelectorAll('[id]'), node => node.id));
    for (const heading of fragment.querySelectorAll('h2,h3,h4,h5,h6')) {
        const title = heading.textContent.replaceAll('\u200b', '').trim();
        if (!title) continue;
        if (!heading.id) {
            const base = title.toLowerCase().replace(/[^\p{L}\p{N}\p{M}_ -]/gu, '')
                .replaceAll(' ', '-') || 'section';
            let slug = base;
            let suffix = 0;
            while (used.has(slug) || document.getElementById(slug)) slug = base + '-' + ++suffix;
            heading.id = slug;
            used.add(slug);
        }
        if (!heading.matches('h2,h3')) continue;
        heading.tabIndex = -1;
        const link = document.createElement('a');
        link.href = '#' + encodeURIComponent(heading.id);
        link.textContent = title;
        if (heading.matches('h3')) link.className = 'subheading';
        links.append(link);
        sections.push({ heading, link });
    }
    if (!sections.length) return;
    outline.hidden = false;
    // 只在展开时计算当前章节，正常滚动不扫描标题。
    outline.addEventListener('toggle', () => {
        if (!outline.open) return;
        const top = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop);
        // 页尾空间可能不够将目标标题顶到导航下方，优先标识仍在视口中的锚点。
        const target = sections.find(({ heading }) => heading.matches(':target'));
        const y = target?.heading.getBoundingClientRect().top;
        const current = y >= top - 1 && y < window.innerHeight ? target :
            sections.findLast(({ heading }) => heading.getBoundingClientRect().top <= top + 1);
        links.querySelector('[aria-current]')?.removeAttribute('aria-current');
        const active = current?.link || links.firstElementChild;
        active.setAttribute('aria-current', 'location');
        links.scrollTop = active.offsetTop - links.clientHeight / 2;
    });
}

document.addEventListener('click', event => {
    if (outline.open && !summary.contains(event.target)) outline.open = false;
});
document.addEventListener('keydown', event => {
    if (outline.open && event.key === 'Escape' && !event.isComposing) {
        event.preventDefault();
        outline.open = false;
        summary.focus({ preventScroll: true });
    }
});
outline.addEventListener('focusout', event => {
    if (event.relatedTarget && !outline.contains(event.relatedTarget)) outline.open = false;
});

export function restoreReadingPosition(content) {
    const saved = history.state;
    if (saved?.scrollY != null) {
        // 离开前已经显示的原图在回退时可能尚未解码。先预留高度再恢复位置。
        for (const image of content.querySelectorAll('img')) {
            const size = saved.imageSizes?.[image.src];
            if (size && !image.hasAttribute('width') && !image.hasAttribute('height')) {
                [image.width, image.height] = size;
            }
        }
        window.scrollTo({ top: saved.scrollY, behavior: 'instant' });
    } else if (location.hash) {
        let slug = location.hash.slice(1);
        try { slug = decodeURIComponent(slug); } catch { /* 保留原始片段 */ }
        const target = document.getElementById(slug);
        if (content.contains(target)) target.scrollIntoView();
    }
    // 页面卸载时，浏览器可能已经撤掉滚动条并按新宽度重新排版。
    let position = window.scrollY;
    window.addEventListener('scroll', () => { position = window.scrollY; }, { passive: true });
    window.addEventListener('pagehide', () => {
        const imageSizes = {};
        for (const image of content.querySelectorAll('img')) {
            if (image.naturalWidth && !image.src.startsWith('data:')) {
                imageSizes[image.src] = [image.naturalWidth, image.naturalHeight];
            }
        }
        history.replaceState({ scrollY: position, imageSizes }, '');
    });
}
