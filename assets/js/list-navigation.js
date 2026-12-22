// 异步列表在浏览器恢复滚动位置时可能仍为空。等卡片就绪再定位。
history.scrollRestoration = 'manual';
window.addEventListener('pagehide', () => {
    const focusId = document.activeElement?.closest('.post-row, .product-posts a')?.id;
    history.replaceState({ scrollY: window.scrollY, focusId }, '');
});

export function restorePosition(list) {
    const saved = history.state;
    const target = document.getElementById(saved?.focusId || location.hash.slice(1));
    // 定位恢复走 instant，避免 scroll-behavior:smooth 让回滚变成动画。
    if (saved?.scrollY != null) window.scrollTo({ top: saved.scrollY, behavior: 'instant' });
    if (!target || !list.contains(target) || !target.getClientRects().length) return;
    const link = target.matches('a') ? target : target.querySelector('a');
    if (saved?.scrollY == null) target.scrollIntoView({ block: 'center', behavior: 'instant' });
    link?.focus({ preventScroll: true });
}
