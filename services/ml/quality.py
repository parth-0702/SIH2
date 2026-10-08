"""Pixel heuristics matching the browser gate, not validated clinical quality scores."""
import numpy as np
from PIL import Image, ImageFilter


def enhance(image):
    """Median denoise, illumination correction and interpolated 8x8 CLAHE.

    Optional operator action only: classifier preprocessing must match training.
    Preserve original geometry; never derive findings from these operations.
    """
    image = image.copy()
    image.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
    rgb = np.asarray(image, dtype=np.float32)
    lum = np.asarray(image.convert('L').filter(ImageFilter.MedianFilter(3)), dtype=np.float32)
    field = lum > 18
    background = np.asarray(Image.fromarray(lum.astype('uint8')).filter(ImageFilter.GaussianBlur(max(image.size) / 20)), dtype=np.float32)
    corrected = np.clip(lum - background + (float(lum[field].mean()) if field.any() else 0), 0, 255).astype('uint8')
    height, width = lum.shape
    maps = np.zeros((8, 8, 256), dtype=float)
    for y in range(8):
        for x in range(8):
            tile = corrected[y * height // 8:(y + 1) * height // 8, x * width // 8:(x + 1) * width // 8]
            hist = np.bincount(tile.ravel(), minlength=256).astype(float)
            clipped = np.minimum(hist, max(1, tile.size * 2 / 256))
            clipped += (hist - clipped).sum() / 256
            maps[y, x] = np.cumsum(clipped) * 255 / max(tile.size, 1)
    gx = np.clip((np.arange(width) + .5) * 8 / width - .5, 0, 7)[None, :]
    gy = np.clip((np.arange(height) + .5) * 8 / height - .5, 0, 7)[:, None]
    x0, y0 = gx.astype(int), gy.astype(int)
    x1, y1 = np.minimum(x0 + 1, 7), np.minimum(y0 + 1, 7)
    fx, fy = gx - x0, gy - y0
    equalized = ((1-fx)*(1-fy)*maps[y0,x0,corrected] + fx*(1-fy)*maps[y0,x1,corrected]
                 + (1-fx)*fy*maps[y1,x0,corrected] + fx*fy*maps[y1,x1,corrected])
    gain = np.where(field, equalized / np.maximum(lum, 1), 1)
    return Image.fromarray(np.uint8(np.clip(rgb * gain[..., None], 0, 255)))


def assess(image):
    rgb = np.asarray(image.resize((256, 256), Image.Resampling.BILINEAR), dtype=float)
    gray = rgb @ np.array([.299, .587, .114])
    field = gray > 18
    count = max(int(field.sum()), 1)
    red = ((rgb[..., 0] > rgb[..., 1] * 1.1) & (rgb[..., 0] > rgb[..., 2] * 1.1) & field).sum() / count
    lap = 4 * gray[1:-1, 1:-1] - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
    values = lap[field[1:-1, 1:-1]]
    focus = round(min(100, float(values.std()) * 7)) if values.size else 0
    illumination = round(max(0, 100 - abs(float(gray[field].sum()) / count - 115) * .85 - (gray > 245).sum() / count * 100))
    coverage = round(min(100, float(field.mean()) / .65 * 100))
    red_channel, green_channel, blue_channel = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    channel_max = rgb.max(axis=2)
    channel_min = rgb.min(axis=2)
    saturation = (channel_max - channel_min) / np.maximum(channel_max, 1)
    warm = ((saturation >= 35 / 255) & (channel_max >= 35) &
            (red_channel >= blue_channel * 1.05) & (red_channel >= green_channel) & field)
    cool = ((blue_channel > red_channel * 1.12) & (saturation > 45 / 255) & field)
    warm_ratio = float(warm.sum()) / count
    cool_ratio = float(cool.sum()) / count
    red_dominance = float(np.median((red_channel / (green_channel + blue_channel + 1))[field])) if field.any() else 0.
    horizontal_edges = np.abs(np.diff(gray, axis=1)) > 28
    vertical_edges = np.abs(np.diff(gray, axis=0)) > 28
    edge_ratio = float((horizontal_edges.mean() + vertical_edges.mean()) / 2)
    fundus_identity = warm_ratio >= .70 and cool_ratio <= .12 and red_dominance >= .95 and edge_ratio <= .14
    status = 'UNGRADABLE' if min(image.size) < 128 or focus < 15 or illumination < 25 or coverage < 25 or red < .2 or not fundus_identity else 'BORDERLINE' if focus < 45 or illumination < 60 or coverage < 65 else 'GOOD'
    feedback = []
    if min(image.size) < 128: feedback.append('Capture at least 128 x 128 pixels.')
    if focus < 45: feedback.append('Refocus the camera and keep the eye steady.')
    if illumination < 60: feedback.append('Adjust illumination and avoid glare.')
    if coverage < 25: feedback.append('Image is not gradable because retinal field of view is insufficient. Please recapture with the camera centred and the retina filling the field.')
    elif coverage < 65: feedback.append('Centre the retina and capture the full field.')
    if red < .2: feedback.append('Image does not resemble a colour fundus photograph.')
    if not fundus_identity: feedback.append('Only retinal fundus-camera photographs are accepted; ordinary photos, posters, screenshots, and documents are rejected.')
    return dict(status=status, focus=focus, illumination=illumination, field=coverage, feedback=feedback, thresholdsValidated=False,
                measurements={'laplacianStd':float(values.std()) if values.size else 0., 'meanFieldIntensity':float(gray[field].sum())/count, 'visibleFraction':float(field.mean()), 'saturatedFraction':float((gray>245).sum())/count,
                              'fundusIdentity':fundus_identity, 'warmRatio':warm_ratio, 'coolRatio':cool_ratio, 'redDominance':red_dominance, 'edgeRatio':edge_ratio},
                limitation='Heuristics do not establish clinical gradability or detect all artifacts, occlusions or out-of-distribution images.')
