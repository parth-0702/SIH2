const size = 256;

export interface CaptureQualityMetrics {
  focus: number;
  exposure: number;
  clippedRatio: number;
  visibleRatio: number;
  focusOk: boolean;
  brightnessOk: boolean;
  fieldOk: boolean;
  issues: string[];
}

export const FOCUS_THRESHOLD = 15 / 7;
export const EXPOSURE_MIN = 40;
export const EXPOSURE_MAX = 220;
export const GLARE_MAX_RATIO = 0.25;
export const VISIBLE_MIN_RATIO = 0.65 * 0.25;

// Capture guidance based on the focus and visible-field measures in services/ml/quality.py.
// The server remains responsible for the final image-quality gate.
export function assessCaptureMetrics(image: ImageBitmap | HTMLVideoElement): CaptureQualityMetrics {
  const w = image instanceof HTMLVideoElement ? image.videoWidth : image.width;
  const h = image instanceof HTMLVideoElement ? image.videoHeight : image.height;
  if (Math.min(w, h) < 128) {
    return {
      focus: 0,
      exposure: 0,
      clippedRatio: 0,
      visibleRatio: 0,
      focusOk: false,
      brightnessOk: false,
      fieldOk: false,
      issues: ['Capture at least 128 × 128 pixels.'],
    };
  }
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Image quality checks are unavailable in this browser.');
  ctx.drawImage(image, 0, 0, size, size);
  const rgba = ctx.getImageData(0, 0, size, size).data;
  const gray = new Float32Array(size * size);
  let visible = 0, brightness = 0, clipped = 0;
  for (let i = 0; i < gray.length; i++) {
    const lum = gray[i] = 0.299 * rgba[4 * i] + 0.587 * rgba[4 * i + 1] + 0.114 * rgba[4 * i + 2];
    if (lum > 18) {
      visible++;
      brightness += lum;
      if (lum > 245) clipped++;
    }
  }
  let count = 0, sum = 0, squares = 0;
  for (let y = 1; y < size - 1; y++) {
    for (let x = 1; x < size - 1; x++) {
      const i = y * size + x;
      if (Math.min(gray[i], gray[i - 1], gray[i + 1], gray[i - size], gray[i + size]) <= 18) continue;
      const lap = 4 * gray[i] - gray[i - 1] - gray[i + 1] - gray[i - size] - gray[i + size];
      count++;
      sum += lap;
      squares += lap * lap;
    }
  }
  const focus = count ? Math.sqrt(Math.max(0, squares / count - (sum / count) ** 2)) : 0;
  const exposure = brightness / Math.max(visible, 1);
  const clippedRatio = clipped / Math.max(visible, 1);
  const visibleRatio = visible / gray.length;

  const focusOk = focus >= FOCUS_THRESHOLD;
  const brightnessOk = exposure >= EXPOSURE_MIN && exposure <= EXPOSURE_MAX && clippedRatio <= GLARE_MAX_RATIO;
  const fieldOk = visibleRatio >= VISIBLE_MIN_RATIO;

  const issues: string[] = [];
  if (!focusOk) issues.push('Too blurry. Refocus the camera and hold it steady.');
  if (exposure < EXPOSURE_MIN) issues.push('Too dark. Adjust the illumination.');
  if (exposure > EXPOSURE_MAX || clippedRatio > GLARE_MAX_RATIO) {
    issues.push('Too bright or too much glare. Reduce the illumination.');
  }
  if (!fieldOk) issues.push('Too little of the retinal field is visible. Centre and capture the full field.');

  return { focus, exposure, clippedRatio, visibleRatio, focusOk, brightnessOk, fieldOk, issues };
}

export function assessCapture(image: ImageBitmap): string[] {
  return assessCaptureMetrics(image).issues;
}
