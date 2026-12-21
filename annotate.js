import { activeNotes, saveNote, watchNotes } from './annotation-store.js';

const CONTEXT = 24;

export function initAnnotations(content) {
    function persist(note) {
        try {
            saveNote(note);
            return true;
        } catch {
            let error = pop.querySelector('[role="alert"]');
            if (!error) {
                error = document.createElement('p');
                error.setAttribute('role', 'alert');
                pop.append(error);
            }
            error.textContent = '无法保存，请检查浏览器的存储权限和可用空间。';
            return false;
        }
    }

    // ---------- 正文文本映射（DOM 文本节点 ⇄ 纯文本偏移） ----------
    function buildTextMap() {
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

    const allIndexOf = (full, text) => {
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
        const list = withCtx.length ? withCtx : idxs;
        return list[Math.min(a.count || 0, list.length - 1)];
    }

    function offsetOf(map, node, offset) {
        if (node.nodeType !== Node.TEXT_NODE) {
            const point = document.createRange();
            point.setStart(node, offset);
            point.collapse(true);
            return map.nodes.find(entry => point.comparePoint(entry.node, 0) >= 0)?.start ?? map.full.length;
        }
        const entry = map.nodes.find(e => e.node === node);
        return entry ? entry.start + offset : null;
    }

    function wrapRange(map, start, end, id) {
        for (const { node, start: s } of map.nodes) {
            const e = s + node.nodeValue.length;
            if (s >= end) break;
            if (e <= start) continue;
            let target = node;
            if (start > s) target = target.splitText(start - s);
            const length = Math.min(e, end) - Math.max(s, start);
            if (length < target.length) target.splitText(length);
            if (!target.nodeValue) continue;
            const mark = document.createElement('mark');
            mark.className = 'text-anno';
            mark.dataset.annoId = id;
            mark.tabIndex = 0;
            mark.setAttribute('role', 'button');
            mark.setAttribute('aria-label', '查看批注：' + target.nodeValue);
            mark.textContent = target.nodeValue;
            target.parentNode.replaceChild(mark, target);
        }
    }

    function unwrap(mark) {
        const parent = mark.parentNode;
        if (!parent) return;
        while (mark.firstChild) parent.insertBefore(mark.firstChild, mark);
        mark.remove();
        parent.normalize();
    }

    function applyAll() {
        content.querySelectorAll('mark.text-anno').forEach(unwrap);
        const notes = activeNotes();
        if (!notes.length) return;
        let map = buildTextMap();
        // 从后往前拆分节点，前面的偏移仍然有效。重叠时才重建映射。
        const ranges = notes.map(note => ({ note, start: locate(map, note) }))
            .filter(range => range.start >= 0)
            .sort((a, b) => b.start - a.start);
        let previous = Infinity;
        for (const { note, start } of ranges) {
            const end = start + note.text.length;
            if (end > previous) map = buildTextMap();
            wrapRange(map, start, end, note.id);
            previous = start;
        }
    }

    // ---------- 浮层 ----------
    let pop = null;
    function closePop() {
        if (pop) { pop.remove(); pop = null; }
    }
    // getRect() 返回锚点的当前视口坐标；返回 null 时保持原位
    function placePop(getRect) {
        const rect = getRect();
        if (!rect || (!rect.top && !rect.left && !rect.width && !rect.height)) return;
        const pad = 8;
        let x = rect.left;
        let y = Math.max(pad, rect.bottom + pad);
        if (y + pop.offsetHeight > window.innerHeight - pad) {
            y = Math.max(pad, Math.min(rect.top, window.innerHeight) - pop.offsetHeight - pad);
        }
        x = Math.max(pad, Math.min(x, window.innerWidth - pop.offsetWidth - pad));
        pop.style.left = `${x}px`;
        pop.style.top = `${y}px`;
    }
    function openPop(getRect, build, mode) {
        closePop();
        pop = document.createElement('div');
        pop.className = 'anno-pop';
        document.body.append(pop);
        build(pop);
        pop._getRect = getRect;
        pop._mode = mode;
        placePop(getRect);
    }
    document.addEventListener('pointerdown', event => {
        if (pop && !pop.contains(event.target) && pop._mode !== 'editor') closePop();
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && pop && !event.isComposing) {
            closePop();
            getSelection()?.removeAllRanges();
        } else if (event.key === 'Tab' && pop?._mode === 'bubble' && !pop.contains(event.target)) {
            event.preventDefault();
            pop.querySelector('button').focus();
        }
    });
    function reposition() {
        if (pop) placePop(pop._getRect);
    }
    window.addEventListener('scroll', reposition, { passive: true });
    window.addEventListener('resize', reposition);

    // selectionchange 同时覆盖鼠标、键盘和触屏选区。
    let stash = null;
    let selectionTimer;
    document.addEventListener('selectionchange', () => {
        clearTimeout(selectionTimer);
        selectionTimer = setTimeout(() => {
            if (pop && pop._mode !== 'bubble') return;
            const sel = getSelection();
            if (!sel.rangeCount || sel.isCollapsed) {
                if (pop && !pop.contains(document.activeElement)) closePop();
                return;
            }
            closePop();
            const range = sel.getRangeAt(0);
            if (!content.contains(range.commonAncestorContainer)) return;
            const map = buildTextMap();
            const startRaw = offsetOf(map, range.startContainer, range.startOffset);
            const endRaw = offsetOf(map, range.endContainer, range.endOffset);
            if (startRaw == null || endRaw == null || endRaw <= startRaw) return;
            const raw = map.full.slice(startRaw, endRaw);
            const lead = raw.length - raw.trimStart().length;
            const trail = raw.length - raw.trimEnd().length;
            const start = startRaw + lead;
            const end = endRaw - trail;
            if (end <= start) return;
            stash = { map, start, end, range: range.cloneRange() };
            openPop(() => (stash && stash.range ? stash.range.getBoundingClientRect() : null), el => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'anno-bubble';
                btn.textContent = '添加批注';
                btn.addEventListener('click', showEditor);
                el.append(btn);
            }, 'bubble');
        }, 80);
    });

    function showEditor() {
        if (!stash) return;
        openPop(() => (stash && stash.range ? stash.range.getBoundingClientRect() : null), el => {
            const ta = document.createElement('textarea');
            ta.className = 'anno-input';
            ta.placeholder = '输入批注内容…';
            ta.setAttribute('aria-label', '批注内容');
            ta.required = true;
            const row = document.createElement('div');
            row.className = 'anno-actions';
            const save = document.createElement('button');
            save.type = 'button';
            save.className = 'anno-save';
            save.textContent = '保存';
            const cancel = document.createElement('button');
            cancel.type = 'button';
            cancel.className = 'anno-cancel';
            cancel.textContent = '取消';
            cancel.addEventListener('click', closePop);
            save.addEventListener('click', saveAnno);
            ta.addEventListener('keydown', e => {
                if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                    saveAnno();
                }
            });
            row.append(save, cancel);
            el.append(ta, row);
            ta.focus({ preventScroll: true });
        }, 'editor');
    }

    function saveAnno() {
        if (!stash || !pop) return;
        const input = pop.querySelector('.anno-input');
        const note = input.value.trim();
        if (!note) {
            input.value = '';
            input.reportValidity();
            return;
        }
        const { map, start, end } = stash;
        const text = map.full.slice(start, end);
        const a = {
            id: 'a' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
            note,
            text,
            prefix: map.full.slice(Math.max(0, start - CONTEXT), start),
            suffix: map.full.slice(end, end + CONTEXT),
            count: allIndexOf(map.full, text).indexOf(start),
            createdAt: Date.now()
        };
        if (!persist(a)) return;
        wrapRange(buildTextMap(), start, end, a.id);
        stash = null;
        closePop();
        getSelection().removeAllRanges();
    }

    // ---------- 点击标记 → 查看/删除 ----------
    content.addEventListener('keydown', event => {
        if (event.target.matches('mark.text-anno') && ['Enter', ' '].includes(event.key)) {
            event.preventDefault();
            event.target.click();
        }
    });
    content.addEventListener('click', e => {
        const mark = e.target.closest('mark.text-anno');
        if (!mark) return;
        e.preventDefault();
        if (pop?._mode === 'editor' || !getSelection().isCollapsed) return;
        const a = activeNotes().find(x => x.id === mark.dataset.annoId);
        if (!a) return;
        openPop(() => (mark.isConnected ? mark.getBoundingClientRect() : null), el => {
            const note = document.createElement('div');
            note.className = 'anno-note';
            note.textContent = a.note;
            const when = document.createElement('div');
            when.className = 'anno-date';
            when.textContent = new Date(a.createdAt).toLocaleString();
            const row = document.createElement('div');
            row.className = 'anno-actions';
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'anno-del';
            del.textContent = '删除';
            del.addEventListener('click', () => {
                // 就地打删除标记而非移除：墓碑随云同步传给其他设备，避免“删了又复活”
                if (!persist({ ...a, deletedAt: Date.now() })) return;
                for (const item of content.querySelectorAll('mark.text-anno')) {
                    if (item.dataset.annoId === a.id) unwrap(item);
                }
                closePop();
            });
            row.append(del);
            el.append(note, when, row);
        }, 'view');
    });

    applyAll();
    watchNotes(applyAll);
}
