const outline = document.querySelector('.outline');
const links = outline.querySelector('.outline-links');
const summary = outline.querySelector('summary');

let sections = [];

// 首次导航时标题可能尚未插入，浏览器不会自动为它补上 :target。
export function fragmentTarget() {
    let id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch { /* 支持含有裸百分号的旧链接 */ }
    return document.getElementById(id);
}

export function setOutline(headings) {
    for (const { link } of sections) link.remove();
    sections = [];
    for (const heading of headings) {
        const title = heading.textContent.replaceAll('\u200b', '').trim();
        const link = document.createElement('a');
        link.href = '#' + encodeURIComponent(heading.id);
        link.textContent = title;
        if (heading.matches('h3')) link.className = 'subheading';
        links.append(link);
        sections.push({ heading, link });
    }
    outline.hidden = !sections.length;
}

// 只在展开时计算当前章节，正常滚动不扫描标题。
outline.addEventListener('toggle', () => {
    if (!outline.open) return;
    const top = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop);
    // 页尾空间可能不够将目标标题顶到导航下方，优先标识仍在视口中的锚点。
    const anchor = fragmentTarget();
    const target = sections.find(({ heading }) => heading === anchor);
    const y = target?.heading.getBoundingClientRect().top;
    const current = y >= top - 1 && y < window.innerHeight ? target :
        sections.findLast(({ heading }) => heading.getBoundingClientRect().top <= top + 1);
    links.querySelector('[aria-current]')?.removeAttribute('aria-current');
    const active = current?.link || links.querySelector('[href="#article-top"]');
    active?.setAttribute('aria-current', 'location');
    links.scrollTop = active ? active.offsetTop - links.clientHeight / 2 : 0;
});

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

// 原生历史遍历恢复滚动，但键盘焦点可能仍停在已离开的小节。
window.addEventListener('hashchange', () => {
    const target = fragmentTarget();
    if (target?.matches('h2,h3,.product-posts a,#article-top')) {
        target.focus({ preventScroll: true });
    } else if (!location.hash) {
        summary.focus({ preventScroll: true });
    }
});

