const dialog = document.querySelector('#preview');
const image = dialog.querySelector('img');
const caption = dialog.querySelector('p');
const previous = dialog.querySelector('.previous');
const next = dialog.querySelector('.next');
let images;
let index;
let gesture;

function show(position) {
    index = (position + images.length) % images.length;
    const entry = images[index];
    image.alt = entry.alt || '';
    image.src = entry.src;
    caption.textContent = `${index + 1} / ${images.length}　${image.alt}`;
}

image.addEventListener('error', () => {
    const preview = images[index].preview;
    if (preview && image.getAttribute('src') !== preview) {
        image.src = preview;
        caption.textContent += '（原图不可用，显示预览图）';
    } else {
        caption.textContent = `${index + 1} / ${images.length}　图片加载失败`;
    }
});

previous.onclick = () => show(index - 1);
next.onclick = () => show(index + 1);
dialog.addEventListener('keydown', event => {
    if (event.metaKey || event.ctrlKey || event.altKey || event.isComposing) return;
    if (event.key === 'ArrowLeft') show(index - 1);
    else if (event.key === 'ArrowRight') show(index + 1);
    else return;
    event.preventDefault();
});
dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
});

// 只接管单指横划，保留纵向滚动和双指缩放。
image.addEventListener('pointerdown', event => {
    gesture = event.isPrimary && event.pointerType !== 'mouse' ? event : null;
});
image.addEventListener('pointercancel', () => { gesture = null; });
image.addEventListener('pointerup', event => {
    if (gesture?.pointerId !== event.pointerId) return;
    const dx = event.clientX - gesture.clientX;
    const dy = event.clientY - gesture.clientY;
    gesture = null;
    if (Math.abs(dx) > Math.max(40, Math.abs(dy) * 1.5)) show(index + (dx < 0 ? 1 : -1));
});

function thumbnail(entry, i) {
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-label', '放大查看' + (entry.alt || '截图 ' + (i + 1)));
    button.setAttribute('aria-haspopup', 'dialog');
    const thumb = new Image();
    thumb.alt = entry.alt || '';
    thumb.loading = 'lazy';
    thumb.decoding = 'async';
    if (entry.width && entry.height) {
        thumb.width = entry.width;
        thumb.height = entry.height;
    }
    if (entry.preview) thumb.addEventListener('error', () => { thumb.src = entry.src; }, { once: true });
    thumb.src = entry.preview || entry.src;
    button.append(thumb);
    return button;
}

export function addGallery(gallery, entries) {
    gallery.hidden = false;
    const buttons = entries.map(thumbnail);
    gallery.append(...buttons);
    gallery.addEventListener('click', event => {
        const i = buttons.indexOf(event.target.closest('button'));
        if (i < 0) return;
        images = entries;
        previous.hidden = next.hidden = entries.length < 2;
        show(i);
        dialog.showModal();
    });
    gallery.addEventListener('keydown', event => {
        if (event.metaKey || event.ctrlKey || event.altKey) return;
        const i = buttons.indexOf(event.target);
        if (i < 0) return;
        if (event.key === 'ArrowLeft') buttons[i - 1]?.focus();
        else if (event.key === 'ArrowRight') buttons[i + 1]?.focus();
        else return;
        event.preventDefault();
    });
}
