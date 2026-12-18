"""Conservative duplicate detection within a single screening, not biometric matching."""
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps


def _preview(raw):
    with Image.open(BytesIO(raw)) as im:
        im.draft('RGB', (640, 640))
        img = ImageOps.exif_transpose(im)
        img.thumbnail((640, 640), Image.Resampling.LANCZOS)
        return np.asarray(img.convert('RGB'))


def _features(img, detector):
    # Limit matches to the interior, away from the circular camera aperture.
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    mask = np.zeros_like(gray)
    cv2.circle(mask, (w // 2, h // 2), int(min(h, w) * .43), 255, -1)
    enhanced = cv2.createCLAHE(2., (8, 8)).apply(gray)
    return detector.detectAndCompute(enhanced, mask)


def _same_detail(first, second):
    a, da = first
    b, db = second
    if da is None or db is None or min(len(da), len(db)) < 18:
        return False
    matches = cv2.BFMatcher().knnMatch(da, db, k=2)
    good = [m for m, n in matches if m.distance < .68 * n.distance]
    if len({m.trainIdx for m in good}) < 18:
        return False
    x = np.float32([a[m.queryIdx].pt for m in good])
    y = np.float32([b[m.trainIdx].pt for m in good])
    matrix, inliers = cv2.estimateAffinePartial2D(x, y, ransacReprojThreshold=2.)
    if matrix is None:
        return False
    keep = inliers.ravel().astype(bool)
    # Require many distributed features to agree on a single rigid alignment.
    return (int(keep.sum()) >= 18 and keep.mean() >= .75
            and min(cv2.contourArea(cv2.convexHull(z[keep])) for z in (x, y)) > 1500)


def same_capture(left, right):
    if left == right:
        return True
    a, b = _preview(left), _preview(right)
    aa = cv2.resize(a, (160, 160), interpolation=cv2.INTER_AREA).astype(np.float32)
    bb = cv2.resize(b, (160, 160), interpolation=cv2.INTER_AREA).astype(np.float32)
    for view in (bb, bb[:, ::-1]):
        for k in range(4):
            diff = aa - np.rot90(view, k)
            if np.mean(diff ** 2) < 12:
                return True
    detector = cv2.SIFT_create(nfeatures=600, contrastThreshold=.012)
    first = _features(a, detector)
    return any(_same_detail(first, _features(view, detector)) for view in (b, cv2.flip(b, 1)))
