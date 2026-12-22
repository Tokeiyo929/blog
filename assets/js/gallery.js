const dialog = document.querySelector('#preview');
const image = dialog.querySelector('img');
const caption = dialog.querySelector('p');
let images;
let index;

function show(next) {
    index = (next + images.length) % images.length;
    const entry = images[index];
    image.alt = entry.alt || '';
    image.src = entry.src;
    caption.textContent = `${index + 1} / ${images.length}　${image.alt}`;
}

dialog.querySelector('.previous').onclick = () => show(index - 1);
dialog.querySelector('.next').onclick = () => show(index + 1);
dialog.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft') show(index - 1);
    else if (event.key === 'ArrowRight') show(index + 1);
    else return;
    event.preventDefault();
});
dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
});

export function addGallery(gallery, entries) {
    gallery.hidden = false;
    entries.forEach((entry, i) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.setAttribute('aria-label', '放大查看' + (entry.alt || '截图 ' + (i + 1)));
        button.setAttribute('aria-haspopup', 'dialog');
        const thumb = new Image();
        thumb.alt = entry.alt || '';
        thumb.loading = 'lazy';
        thumb.decoding = 'async';
        thumb.src = entry.src;
        button.append(thumb);
        button.addEventListener('click', () => {
            images = entries;
            show(i);
            for (const step of dialog.querySelectorAll('[type=button]')) step.hidden = entries.length < 2;
            dialog.showModal();
        });
        gallery.append(button);
    });
}
