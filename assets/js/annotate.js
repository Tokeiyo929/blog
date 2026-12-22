import { activeNotes, saveNote, watchNotes } from './annotation-store.js';
import { allIndexOf, applyHighlights, buildTextMap, offsetOf } from './annotation-ranges.js';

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
            reposition();
            return false;
        }
    }

    // 仅在正文节点变化后重建索引。选区拖动期间复用同一份映射。
    let textMap;
    let notes = [];
    let highlights;
    function applyAll(updated = activeNotes()) {
        notes = updated;
        highlights = applyHighlights(content, notes);
        textMap = null;
    }

    // ---------- 浮层 ----------
    let pop = null;
    function closePop() {
        if (!pop) return;
        if (pop.open) pop.close();
        pop.remove();
        pop = null;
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
        pop = document.createElement(mode === 'bubble' ? 'div' : 'dialog');
        pop.className = 'anno-pop';
        document.body.append(pop);
        build(pop);
        pop._getRect = getRect;
        pop._mode = mode;
        if (mode !== 'bubble') {
            pop.setAttribute('aria-label', mode === 'editor' ? '添加批注' : '查看批注');
            pop.addEventListener('cancel', event => {
                event.preventDefault();
                closePop();
            });
            pop.showModal();
        }
        placePop(getRect);
    }
    document.addEventListener('pointerdown', event => {
        if (pop?._mode === 'bubble' && !pop.contains(event.target)) closePop();
        if (pop?._mode === 'view' && event.target === pop) {
            const rect = pop.getBoundingClientRect();
            if (event.clientX < rect.left || event.clientX > rect.right ||
                event.clientY < rect.top || event.clientY > rect.bottom) closePop();
        }
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && pop && !event.isComposing) {
            event.preventDefault();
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
    window.addEventListener('scroll', reposition, { passive: true, capture: true });
    window.addEventListener('resize', reposition);

    // selectionchange 同时覆盖鼠标、键盘和触屏选区。
    let stash = null;
    let selectionTimer;
    function onSelectionChange() {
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
            const map = textMap ??= buildTextMap(content);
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
            openPop(() => stash?.range.getBoundingClientRect(), el => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'anno-bubble';
                btn.textContent = '添加批注';
                btn.addEventListener('click', showEditor);
                el.append(btn);
            }, 'bubble');
        }, 80);
    }

    function showEditor() {
        if (!stash) return;
        openPop(() => stash?.range.getBoundingClientRect(), el => {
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
                if (!e.isComposing && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                    saveAnno();
                }
            });
            row.append(save, cancel);
            el.append(ta, row);
            ta.autofocus = true;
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
        stash = null;
        closePop();
        applyAll();
        const saved = [...highlights.keys()].find(mark => highlights.get(mark).includes(a.id));
        saved?.focus({ preventScroll: true });
        getSelection().removeAllRanges();
    }

    // ---------- 点击标记 → 查看/删除 ----------
    content.addEventListener('keydown', event => {
        if (highlights.has(event.target) && ['Enter', ' '].includes(event.key)) {
            event.preventDefault();
            event.target.click();
        }
    });
    content.addEventListener('click', e => {
        const mark = e.target.closest('mark.text-anno');
        if (!highlights.has(mark)) return;
        e.preventDefault();
        if (pop?._mode === 'editor' || !getSelection().isCollapsed) return;
        const selected = notes.filter(note => highlights.get(mark).includes(note.id));
        if (!selected.length) return;
        mark.focus({ preventScroll: true });
        openPop(() => mark.getBoundingClientRect(), el => {
            const close = document.createElement('button');
            close.type = 'button';
            close.className = 'anno-cancel';
            close.textContent = '关闭';
            close.autofocus = true;
            close.addEventListener('click', closePop);
            for (const note of selected) el.append(noteView(note));
            el.append(close);
        }, 'view');
    });

    function noteView(entry) {
        const section = document.createElement('section');
        const note = document.createElement('div');
        note.className = 'anno-note';
        note.textContent = entry.note;
        const when = document.createElement('div');
        when.className = 'anno-date';
        when.textContent = new Date(entry.createdAt).toLocaleString();
        const del = document.createElement('button');
        del.type = 'button';
        del.className = 'anno-del';
        del.textContent = '删除';
        del.addEventListener('click', () => {
            if (!persist({ ...entry, deletedAt: Date.now() })) return;
            closePop();
            applyAll();
        });
        section.append(note, when, del);
        return section;
    }

    applyAll();
    document.addEventListener('selectionchange', onSelectionChange);
    if (!getSelection().isCollapsed) onSelectionChange();
    watchNotes(() => {
        const updated = activeNotes();
        if (JSON.stringify(updated) === JSON.stringify(notes)) return;
        if (pop?._mode !== 'editor') closePop();
        applyAll(updated);
    });
}
