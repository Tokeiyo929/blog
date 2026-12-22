// 本地和线上按文件名合并。删除记录与正文一起参与同步，防止旧副本复活。
const STORE_KEY = 'blog-annotations';
const CLOUD_KEY = 'blog-anno-cloud';
const GIST_URL = 'https://api.github.com/gists/70cd2d22d55555601e34ac21b157b05c';
const GIST_FILE = 'annotations.json';
const article = location.pathname.split('/').pop();

function entries(source) {
    if (!source || typeof source !== 'object' || Array.isArray(source)) {
        throw new Error('批注存储格式无效');
    }
    return Object.entries(source);
}

function merge(...sources) {
    const articles = new Map();
    for (const source of sources) {
        for (const [path, notes] of entries(source)) {
            const key = path.split('/').pop();
            if (!Array.isArray(notes)) throw new Error('批注列表格式无效');
            if (!articles.has(key)) articles.set(key, new Map());
            const byId = articles.get(key);
            for (const note of notes) {
                if (!note?.id || typeof note.text !== 'string') throw new Error('批注数据无效');
                const old = byId.get(note.id);
                if (!old || (note.deletedAt || 0) > (old.deletedAt || 0)) byId.set(note.id, note);
            }
        }
    }
    return Object.fromEntries(Array.from(articles, ([key, notes]) =>
        [key, Array.from(notes.values()).sort((a, b) => a.createdAt - b.createdAt)]));
}

function read() {
    return JSON.parse(localStorage.getItem(STORE_KEY) ?? '{}');
}

// 本地只校验和合并当前文章的记录。其他文章的旧路径与异常值留到完整同步时处理。
function articleEntries(data) {
    return entries(data).filter(([path]) => path.split('/').pop() === article);
}

export function activeNotes() {
    try {
        const current = Object.fromEntries(articleEntries(read()));
        return (merge(current)[article] || []).filter(note => !note.deletedAt);
    } catch (error) {
        console.warn('批注不可用', error);
        return [];
    }
}

let timer;
let pending = Promise.resolve();

export function saveNote(note) {
    const data = read();
    const current = articleEntries(data);
    const updated = merge(Object.fromEntries(current), { [article]: [note] });
    for (const [key] of current) delete data[key];
    data[article] = updated[article];
    localStorage.setItem(STORE_KEY, JSON.stringify(data));
    clearTimeout(timer);
    timer = setTimeout(scheduleSync, 800);
}

let refresh;
export function watchNotes(onChange) {
    refresh = onChange;
    window.addEventListener('storage', event => {
        if (event.storageArea === localStorage && (event.key === STORE_KEY || event.key === null)) refresh();
    });
    scheduleSync();
}

function scheduleSync() {
    pending = pending.then(sync).catch(error => console.warn('批注同步失败，保留本地数据', error));
}

function cloudToken() {
    return JSON.parse(localStorage.getItem(CLOUD_KEY) || '{}')?.token;
}

async function sync() {
    const token = cloudToken();
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github+json' };
    const response = await fetch(GIST_URL, { headers, cache: 'no-store' });
    if (!response.ok) throw new Error('Gist GET ' + response.status);
    const file = (await response.json()).files?.[GIST_FILE];
    // 另一个标签页可能在请求期间关闭同步或切换账号。
    if (token !== cloudToken()) return;
    if (!file || file.truncated || !file.content) throw new Error('远端批注文件缺失或不完整');
    const remote = JSON.parse(file.content);
    const local = read();
    const merged = JSON.stringify(merge(remote, local));
    if (merged !== JSON.stringify(local)) {
        localStorage.setItem(STORE_KEY, merged);
        refresh();
    }
    if (merged === JSON.stringify(remote)) return;
    const result = await fetch(GIST_URL, {
        method: 'PATCH',
        headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ files: { [GIST_FILE]: { content: merged } } })
    });
    if (!result.ok) throw new Error('Gist PATCH ' + result.status);
}

window.setAnnoCloud = token => {
    localStorage.setItem(CLOUD_KEY, JSON.stringify({ token }));
    location.reload();
};
window.clearAnnoCloud = () => {
    localStorage.removeItem(CLOUD_KEY);
    location.reload();
};
