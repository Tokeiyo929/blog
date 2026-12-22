import { fragmentTarget } from './section-nav.js';

// 跨页返回时异步列表可能仍为空。保留浏览器对同页前进/后退的滚动恢复。
window.addEventListener('pagehide', () => {
    const focusId = document.activeElement?.closest('.product-posts a, h2[id]')?.id;
    history.replaceState({ scrollY: window.scrollY, focusId }, '');
});

export function restorePosition(list) {
    const saved = history.state;
    const target = saved?.focusId ? document.getElementById(saved.focusId) : fragmentTarget();
    // 定位恢复走 instant，避免 scroll-behavior:smooth 让回滚变成动画。
    if (saved?.scrollY != null) window.scrollTo({ top: saved.scrollY, behavior: 'instant' });
    if (!target?.matches('.product-posts a, h2[id]') || !list.contains(target) || !target.getClientRects().length) return;
    if (saved?.scrollY == null) target.scrollIntoView({ block: 'center', behavior: 'instant' });
    target.focus({ preventScroll: true });
}
