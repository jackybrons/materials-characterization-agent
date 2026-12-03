"""Prepare a fixed, annotated SEM regression subset from Zenodo record 21263625."""
import argparse
import io
import json
import math
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent
URL = 'https://zenodo.org/api/records/21263625/files/seg6/content'
LABELS = {'ABO₃': 1, 'PbI₂': 2, 'defect': 3}
CROP = (0, 0, 512, 512)


def prepare(archive):
    output = ROOT / 'perovskite'
    output.mkdir(parents=True, exist_ok=True)
    samples = []
    with ZipFile(archive) as source:
        for number in range(1, 7):
            key = f'{number:02}'
            original = f'raw/addtrain/{key}.png'
            image = Image.open(io.BytesIO(source.read(original))).convert('L')
            annotation = json.loads(source.read(f'raw/addtrain/{key}.json'))
            mask = Image.new('L', image.size)
            draw = ImageDraw.Draw(mask)
            for shape in annotation['shapes']:
                points = [tuple(point) for point in shape['points']]
                value = LABELS[shape['label']]
                if shape['shape_type'] == 'polygon':
                    draw.polygon(points, fill=value)
                elif shape['shape_type'] == 'circle':
                    (x, y), edge = points
                    radius = math.dist((x, y), edge)
                    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=value)
                else:
                    raise ValueError(f"{key}: unsupported shape {shape['shape_type']}")
            image.crop(CROP).save(output / f'{key}.png')
            mask.crop(CROP).save(output / f'{key}-labels.png')
            # Keep original coordinates and labels for inspection, without embedded image data.
            annotation.pop('imageData', None)
            (output / f'{key}-annotations.json').write_text(
                json.dumps(annotation, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            bar_nm, bar_px = (1000, 90) if number <= 2 else (200, 36)
            samples.append({
                'dataset_id': f'zenodo:21263625:SEM:{key}:roi512',
                'name': f'标准测试 SEM · Perovskite {key}', 'kind': 'SEM',
                'batch': f'批次未确认 · Zenodo 21263625 · {key}',
                'dataset_collection': 'zenodo-21263625-regression',
                'source': f'Wang, Yixi · Zenodo 21263625 · {key}',
                'notes': '公开标注集固定回归子集；原图左上 512×512 px，无缩放。'
                         '尺度由原图标尺估计；标注可用于前景覆盖评测，亮区不等于晶粒或物相。'
                         '未证明与 XPS 同片，也不是作者独立测试集。',
                'image_file': f'perovskite/{key}.png',
                'reference_file': f'perovskite/{key}-labels.png',
                'annotation_file': f'perovskite/{key}-annotations.json',
                'nm_per_pixel': bar_nm / bar_px,
                'provenance': {
                    'doi': '10.5281/zenodo.21263625',
                    'url': 'https://zenodo.org/records/21263625',
                    'authors': 'Wang, Yixi',
                    'title': 'Prior-Guided SEM Image Segmentation Dataset',
                    'license': 'CC BY 4.0',
                    'license_url': 'https://creativecommons.org/licenses/by/4.0/',
                    'download_url': URL, 'archive_member': original,
                    'original_size': list(image.size), 'crop_bbox_xyxy': list(CROP),
                    'scale_bar_nm': bar_nm, 'scale_bar_width_pixels': bar_px,
                    'scale_bar_endpoint_centers_x': [26, 26 + bar_px],
                    'scale_method': '原图标尺两端竖线中心间距；未进行仪器尺度校准，约 ±1–2 px。',
                    'identity_level': 'image',
                    'import_transformation': '灰度转换、左上矩形裁剪；无缩放、增强或平滑。'
                }
            })
    manifest = {
        'title': 'Perovskite SEM annotated regression subset',
        'version': 'Zenodo 21263625 v1 / ROI subset v1',
        'source_annotation_count': 86,
        'selection': '原始编号 01–06，固定选取，不按当前算法得分筛选。',
        'purpose': '回归与前景覆盖基线；不作为独立泛化测试或认证标准。',
        'label_values': {str(value): key for key, value in LABELS.items()},
        'background_value': 0, 'evaluation_foreground_values': [1, 2],
        'rasterization': 'Pillow polygon / ellipse fill，circle 两点为圆心及圆周点；源标注顺序覆盖；原尺寸栅格化后裁剪。',
        'samples': samples,
    }
    (output / 'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ROOT / 'original' / 'seg6')
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    if args.download:
        args.archive.parent.mkdir(parents=True, exist_ok=True)
        urlretrieve(URL, args.archive)
    manifest = prepare(args.archive)
    print(f"Prepared {len(manifest['samples'])} image/label pairs")
