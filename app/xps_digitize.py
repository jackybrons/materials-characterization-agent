"""Digitize a selected XPS trace after explicit pixel/axis calibration."""
import io

import numpy as np
from PIL import Image, UnidentifiedImageError


def digitize(content, calibration):
    try:
        original_image = Image.open(io.BytesIO(content))
        if original_image.format not in ['PNG', 'JPEG']: raise ValueError('请使用PNG或JPG谱图')
        media_type = Image.MIME[original_image.format]
        image = original_image.convert('RGB')
    except (UnidentifiedImageError, OSError) as exc: raise ValueError('图片无法读取，请使用PNG或JPG谱图') from exc
    pixels = np.asarray(image, dtype=float)
    height, width = pixels.shape[:2]
    try:
        left, bottom = map(float, calibration['bottom_left'])
        right, top = map(float, calibration['top_right'])
        seed_x, seed_y = map(float, calibration['trace_point'])
        xleft, xright = float(calibration['energy_left']), float(calibration['energy_right'])
        ybottom, ytop = float(calibration['intensity_bottom']), float(calibration['intensity_top'])
        tolerance = float(calibration.get('color_tolerance', 65))
    except (KeyError, TypeError, ValueError) as exc: raise ValueError('请填写两端轴值，并选择绘图区左下、右上角和原始谱线') from exc
    if not np.isfinite([left, right, bottom, top, seed_x, seed_y, xleft, xright, ybottom, ytop, tolerance]).all():
        raise ValueError('标定坐标和轴值必须是有限数值')
    if not (0 <= left < right < width and 0 <= top < bottom < height): raise ValueError('绘图区应由左下角和右上角框定，且位于图片内部')
    if not (left < seed_x < right and top < seed_y < bottom): raise ValueError('请在所选绘图区内部点击原始谱线')
    if xleft == xright or ytop <= ybottom: raise ValueError('结合能两端不能相同，强度上限必须大于下限')
    if not 5 <= tolerance <= 150: raise ValueError('颜色容差需在5到150之间')
    ix, iy = int(round(seed_x)), int(round(seed_y))
    color = pixels[iy, ix]
    if np.min(color) > 240: raise ValueError('选中的点接近白色背景，请放大后重新点击原始谱线')
    x0, x1, y0, y1 = int(np.ceil(left))+2, int(np.floor(right))-1, int(np.ceil(top))+2, int(np.floor(bottom))-1
    if x1-x0 < 30 or y1-y0 < 10: raise ValueError('绘图区太小，请使用更清晰的原始谱图')
    crop = pixels[y0:y1, x0:x1]
    distance = np.linalg.norm(crop-color, axis=2)
    mask = distance <= tolerance
    # Follow the selected colour from the selected point in both directions.
    # Missing columns remain missing; no invented bridge across a hidden trace.
    def candidates(column):
        ys = np.flatnonzero(mask[:, column])
        if not len(ys): return []
        groups = np.split(ys, np.flatnonzero(np.diff(ys)>2)+1)
        return [float(np.median(g)) for g in groups]
    seed_column = int(np.clip(ix-x0, 0, x1-x0-1))
    found = {}
    for columns in [range(seed_column, x1-x0), range(seed_column-1, -1, -1)]:
        previous = seed_y-y0
        for column in columns:
            values = candidates(column)
            if not values: continue
            chosen = min(values, key=lambda v: abs(v-previous))
            found[column] = chosen
            previous = chosen
    if len(found) < 30: raise ValueError('未提取到足够连续的谱线点，请检查曲线颜色、绘图区和图片清晰度')
    cols = np.array(sorted(found))
    rows = np.array([found[c] for c in cols])
    x = xleft+(cols+x0-left)/(right-left)*(xright-xleft)
    y = ybottom+(bottom-(rows+y0))/(bottom-top)*(ytop-ybottom)
    order = np.argsort(x)
    curve = {'x': x[order].tolist(), 'y': y[order].tolist()}
    metadata = {'calibration': calibration, 'image_width': width, 'image_height': height, 'image_media_type': media_type,
        'trace_rgb': color.astype(int).tolist(), 'extracted_points': len(found),
        'column_coverage': len(found)/(x1-x0), 'energy_per_pixel_eV': abs(xright-xleft)/(right-left),
        'intensity_per_pixel': (ytop-ybottom)/(bottom-top),
        'method': '人工轴标定与谱线颜色选择；按列沿选中谱线跟踪，缺失列不插值。',
        'limitations': '图片数字化保留像素和曲线选择误差；同色交叉曲线需要人工核对，不能恢复原始计数噪声。'}
    return curve, metadata


def detect_panels(content):
    """Propose plot frames from visible L-shaped axes; calibration remains explicit."""
    with Image.open(io.BytesIO(content)) as source:
        if source.format not in ('PNG', 'JPEG'):
            raise ValueError('请使用 PNG/JPG')
        pixels = np.asarray(source.convert('RGB'))
    height, width = pixels.shape[:2]
    dark = pixels.mean(axis=2) < 145
    def segments(mask, minimum):
        indices = np.flatnonzero(mask)
        if not len(indices):
            return []
        return [(int(g[0]),int(g[-1])) for g in np.split(indices,np.flatnonzero(np.diff(indices)>3)+1)
                if g[-1]-g[0] >= minimum]
    verticals = []
    for x in range(width):
        for top,bottom in segments(dark[:,x],max(40,height*.08)):
            if not any(abs(x-a)<5 and abs(top-b)<8 and abs(bottom-c)<8 for a,b,c in verticals):
                verticals.append((x,top,bottom))
    panels = []
    for left,top,bottom in verticals:
        for y in range(max(0,bottom-4),min(height,bottom+5)):
            candidates = [(a,b) for a,b in segments(dark[y],max(60,width*.12)) if abs(a-left)<max(8,width*.015)]
            if candidates:
                _,right = max(candidates,key=lambda p:p[1]-p[0])
                panels.append({'left':left,'top':top,'right':right,'bottom':y})
                break
    return {'width':width,'height':height,'panels':sorted(panels,key=lambda p:(p['top'],p['left'])),
            'note':'根据可见直角坐标轴提出子图框；请核对边界、填写轴值并选择原始谱线。'}
