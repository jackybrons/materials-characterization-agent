"""Reproduce two publication-panel crops; no inferred or generated microscopy pixels."""
import json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
URL = 'https://media.springernature.com/full/springer-static/image/art%3A10.1038%2Fs41467-023-41853-y/MediaObjects/41467_2023_41853_Fig2_HTML.png'
DOI = '10.1038/s41467-023-41853-y'
image = Image.open(ROOT / 'original-figure2.png')
entries = []
for label, panel, bbox, scalebar in [
    ('Control', '2a', [8, 56, 406, 325], [276, 377, 390, 384]),
    ('LOS', '2b', [429, 56, 827, 325], [694, 375, 808, 381]),
]:
    filename = f'{label}-SEM.png'
    crop = image.crop(bbox)
    crop.save(ROOT / filename)
    entries.append({
        'dataset_id':f's41467-023-41853-y:SEM:{label}',
        'name':f'真实 SEM · {label}', 'kind':'SEM', 'batch':'s41467-023-41853-y',
        'source':f'Nature Communications 2023 · Fig. {panel}',
        'notes':'作者发表的真实 SEM 图像面板裁剪，非仪器原生图像。仅保留无标签和标尺的矩形视野；物理尺度从发表图的 1 μm 标尺估计。阈值分割结果需专家检查，不是作者晶粒统计结论。',
        'image_file':f'sem/{filename}', 'nm_per_pixel':1000/114,
        'specimen_id':f'{DOI}/{label}',
        'provenance':{
            'doi':DOI,'url':f'https://www.nature.com/articles/s41467-023-41853-y',
            'authors':'Tian Chen et al.',
            'title':'Inhibition of defect-induced α-to-δ phase transition for efficient and stable formamidinium perovskite solar cells',
            'license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/',
            'download_url':URL,'original_file':'sem/original-figure2.png',
            'original_size':[1751,982],'crop_bbox_xyxy':bbox,
            'crop_convention':'Pillow left/top inclusive, right/bottom exclusive; original pixels, no resizing',
            'scale_bar_nm':1000,'scale_bar_bbox_xyxy':scalebar,'scale_bar_width_pixels':114,
            'scale_method':'Approximate outer extent of published 1 μm white bar; 112 pure-white core pixels with antialiased outer edges (~114 px). 1000/114 nm per original publication pixel.',
            'scale_uncertainty':'Approximately 1–2 pixels at the bar edges; publication resampling also limits precision. Not instrument calibration.',
            'data_level':'processed publication SEM panel, cropped from publisher figure; not instrument-native acquisition',
            'identity_level':'treatment_group','sample_label':label,'figure':panel,
            'transformations':'Rectangular cropping only. No denoising, contrast enhancement, rescaling, inpainting or generative image editing.',
            'downloaded_on':'2026-12-03',
        },
    })
(ROOT / 'sem-manifest.json').write_text(json.dumps({'samples':entries},ensure_ascii=False,indent=2),encoding='utf-8')
print('Prepared two real SEM publication crops and source metadata.')
