import { fragmentTarget, setOutline } from './section-nav.js';

export function buildOutline(fragment) {
    const headings = [];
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
        headings.push(heading);
    }
    setOutline(headings);
}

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
        const target = fragmentTarget();
        if (content.contains(target)) target.scrollIntoView({ behavior: 'instant' });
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
