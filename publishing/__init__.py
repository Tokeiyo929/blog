"""发布工具共享的文件操作。"""

from pathlib import Path
from tempfile import NamedTemporaryFile

PRODUCTS = Path('products.json')


def write_file(path, data):
    """先在同目录写完，单文件替换失败时保留原件。"""
    if path.exists() and path.read_bytes() == data:
        return
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
