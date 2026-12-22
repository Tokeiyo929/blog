// Prism 主包已包含 markup、CSS、clike 和 JavaScript。
const aliases = {
    py: 'python', sh: 'bash', shell: 'bash', md: 'markdown', yml: 'yaml',
    cs: 'csharp', dotnet: 'csharp', ts: 'typescript', kt: 'kotlin',
    kts: 'kotlin', apache: 'apacheconf', webmanifest: 'json'
};
const components = new Set([
    'python', 'bash', 'json', 'markdown', 'yaml', 'csharp', 'typescript',
    'powershell', 'kotlin', 'java', 'apacheconf'
]);
// 代码块头部展示友好名，未收录的语言回退到原始标记。
const labels = {
    csharp: 'C#', fsharp: 'F#', cpp: 'C++', powershell: 'PowerShell',
    typescript: 'TypeScript', javascript: 'JavaScript', markup: 'HTML',
    text: '文本', python: 'Python', bash: 'Bash', json: 'JSON',
    yaml: 'YAML', markdown: 'Markdown', kotlin: 'Kotlin', java: 'Java',
    apacheconf: 'Apache', css: 'CSS', xml: 'XML', rust: 'Rust', go: 'Go'
};

function loadScript(path) {
    return new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.dataset.manual = '';
        script.src = 'vendor/prism/' + path;
        script.onload = resolve;
        script.onerror = () => reject(new Error('无法加载 ' + path));
        document.head.append(script);
    });
}

async function copyCode(button, text) {
    let copied = false;
    try {
        await navigator.clipboard.writeText(text);
        copied = true;
    } catch {
        const area = document.createElement('textarea');
        area.className = 'visually-hidden';
        area.value = text;
        document.body.append(area);
        try {
            area.select();
            copied = document.execCommand('copy');
        } catch {
            copied = false;
        } finally {
            area.remove();
            button.focus({ preventScroll: true });
        }
    }
    button.textContent = copied ? '已复制' : '复制失败';
    clearTimeout(button.resetTimer);
    button.resetTimer = setTimeout(() => { button.textContent = '复制代码'; }, 2000);
}

export async function prepareCode(container) {
    const blocks = container.querySelectorAll('pre > code');
    if (!blocks.length) return;

    const languages = new Set();
    for (const code of blocks) {
        const lang = code.className.match(/\blanguage-([\w-]+)/i)?.[1].toLowerCase() || 'text';
        const component = Object.hasOwn(aliases, lang) ? aliases[lang] : lang;
        if (components.has(component)) languages.add(component);

        const pre = code.parentElement;
        code.className = 'language-' + component;
        pre.className = 'line-numbers language-' + component;
        const wrapper = document.createElement('div');
        wrapper.className = 'code-block-wrapper';
        const header = document.createElement('div');
        header.className = 'code-block-header';
        header.textContent = labels[lang] ?? labels[component] ?? lang;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'code-copy-button';
        button.textContent = '复制代码';
        button.setAttribute('aria-live', 'polite');
        const source = code.textContent;
        button.addEventListener('click', () => copyCode(button, source));
        header.append(button);
        pre.replaceWith(wrapper);
        wrapper.append(header, pre);
    }

    // 亮色用 Prism 默认主题，暗色主题包在 prefers-color-scheme 里后置覆盖。
    for (const path of ['themes/prism', 'themes/prism-tomorrow', 'plugins/line-numbers/prism-line-numbers']) {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = 'vendor/prism/' + path + '.min.css';
        document.head.append(link);
    }
    await loadScript('prism.min.js');
    const scripts = ['plugins/line-numbers/prism-line-numbers.min.js',
        ...Array.from(languages, lang => `components/prism-${lang}.min.js`)];
    const results = await Promise.allSettled(scripts.map(loadScript));
    for (const result of results) {
        if (result.status === 'rejected') console.warn(result.reason);
    }
    Prism.highlightAllUnder(container);
}
