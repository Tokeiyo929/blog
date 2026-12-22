"""在仓库根目录运行 python -m publishing.gallery，刷新配置中指定的产品预览图。"""

import json
import sys
from io import BytesIO
from pathlib import Path

from publishing import PRODUCTS, write_file


def refresh_previews():
    from PIL import Image, ImageOps

    products = json.loads(PRODUCTS.read_text(encoding='utf-8-sig'))['products']
    images = [image for product in products for image in product.get('images', [])]
    originals = {Path(image['src']).resolve() for image in images}
    outputs = {}
    for image in images:
        if not image.get('preview'):
            continue
        target = Path(image['preview']).resolve()
        if (not target.is_relative_to(Path('assets/products').resolve()) or target.suffix != '.webp'
                or target in originals or target in outputs):
            raise ValueError(f'预览图路径无效或重复：{target}')
        with Image.open(image['src']) as source:
            preview = ImageOps.exif_transpose(source)
            if preview.size != (image.get('width'), image.get('height')):
                raise ValueError(f"{image['src']} 请更新 width、height 为 {preview.size}")
            preview.thumbnail((480, 480), Image.Resampling.LANCZOS)
            data = BytesIO()
            preview.save(data, 'WEBP', quality=82)
            outputs[target] = data.getvalue()
    for target, data in outputs.items():
        write_file(target, data)
    print(f'已同步 {len(outputs)} 张产品预览图')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    try:
        refresh_previews()
    except ImportError:
        sys.exit('预览图生成需要 python -m pip install Pillow')
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f'生成失败：{error}')
