// ---------- 正文文本映射（DOM 文本节点 ⇄ 纯文本偏移） ----------
export function buildTextMap(content) {
    const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let full = '';
    let n;
    while ((n = walker.nextNode())) {
        if (n.parentElement.closest('.code-block-header, .line-numbers-rows')) continue;
        nodes.push({ node: n, start: full.length });
        full += n.nodeValue;
    }
    return { nodes, full };
}

export const allIndexOf = (full, text) => {
    const idxs = [];
    let i = 0;
    while (text && (i = full.indexOf(text, i)) !== -1) { idxs.push(i); i += 1; }
    return idxs;
};

// 优先按前后文定位，其次按出现次序
function locate(map, a) {
    const idxs = allIndexOf(map.full, a.text);
    if (!idxs.length) return -1;
    const withCtx = idxs.filter(i =>
        (!a.prefix || map.full.slice(Math.max(0, i - a.prefix.length), i) === a.prefix) &&
        (!a.suffix || map.full.slice(i + a.text.length, i + a.text.length + a.suffix.length) === a.suffix));
    const original = idxs[a.count || 0];
    if (withCtx.length) return withCtx.includes(original) ? original : withCtx[0];
    return original ?? idxs[idxs.length - 1];
}

export function offsetOf(map, node, offset) {
    if (node.nodeType !== Node.TEXT_NODE) {
        const point = document.createRange();
        point.setStart(node, offset);
        point.collapse(true);
        return map.nodes.find(entry => point.comparePoint(entry.node, 0) >= 0)?.start ?? map.full.length;
    }
    const entry = map.nodes.find(e => e.node === node);
    return entry ? entry.start + offset : null;
}

// 在每个起止点更新覆盖当前片段的批注。一次遍历完成拆分，避免嵌套按钮。
export function applyHighlights(content, notes) {
    const parents = new Set();
    for (const mark of content.querySelectorAll('mark.text-anno')) {
        parents.add(mark.parentNode);
        mark.replaceWith(...mark.childNodes);
    }
    for (const parent of parents) parent.normalize();
    const highlights = new Map();
    if (!notes.length) return highlights;

    const map = buildTextMap(content);
    const boundaries = [];
    for (const note of notes) {
        const start = locate(map, note);
        if (start < 0) continue;
        boundaries.push({ at: start, id: note.id, add: true },
            { at: start + note.text.length, id: note.id, add: false });
    }
    boundaries.sort((a, b) => a.at - b.at);

    const active = new Set();
    const focusable = new Set();
    let i = 0;
    for (const { node, start } of map.nodes) {
        const end = start + node.length;
        let pos = start;
        let part = node;
        while (pos < end) {
            while (boundaries[i]?.at === pos) {
                const { add, id } = boundaries[i++];
                if (add) active.add(id);
                else active.delete(id);
            }
            const next = Math.min(end, boundaries[i]?.at ?? end);
            const rest = next < end ? part.splitText(next - pos) : null;
            if (active.size) {
                const mark = document.createElement('mark');
                mark.className = 'text-anno';
                const ids = [...active];
                highlights.set(mark, ids);
                const group = JSON.stringify(ids);
                mark.tabIndex = focusable.has(group) ? -1 : 0;
                focusable.add(group);
                mark.setAttribute('role', 'button');
                mark.setAttribute('aria-label', '查看批注：' + part.data);
                part.replaceWith(mark);
                mark.append(part);
            }
            part = rest;
            pos = next;
        }
    }
    return highlights;
}
