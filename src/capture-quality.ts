const SAMPLE_SIZE = 256;
const MIN_IMAGE_SIDE = 128;
const BACKGROUND_LUMINANCE = 18;
const CLIPPED_LUMINANCE = 245;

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

// Measure the spread of the Laplacian inside the visible field. Excluding
// neighbours on the dark border prevents the rim from inflating the focus score.
function measureFocus(gray: Float32Array): number {
  let count = 0;
  let sum = 0;
  let sumOfSquares = 0;
  for (let y = 1; y < SAMPLE_SIZE - 1; y++) {
    for (let x = 1; x < SAMPLE_SIZE - 1; x++) {
      const index = y * SAMPLE_SIZE + x;
      const center = gray[index];
      const left = gray[index - 1];
      const right = gray[index + 1];
      const above = gray[index - SAMPLE_SIZE];
      const below = gray[index + SAMPLE_SIZE];
      if (Math.min(center, left, right, above, below) <= BACKGROUND_LUMINANCE) continue;

      const laplacian = 4 * center - left - right - above - below;
      count++;
      sum += laplacian;
      sumOfSquares += laplacian * laplacian;
    }
  }
  if (!count) return 0;
  const variance = sumOfSquares / count - (sum / count) ** 2;
  return Math.sqrt(Math.max(0, variance));
}

// Capture guidance based on the focus and visible-field measures in services/ml/quality.py.
// The server remains responsible for the final image-quality gate.
export function assessCaptureMetrics(image: ImageBitmap | HTMLVideoElement): CaptureQualityMetrics {
  const width = image instanceof HTMLVideoElement ? image.videoWidth : image.width;
  const height = image instanceof HTMLVideoElement ? image.videoHeight : image.height;
  if (Math.min(width, height) < MIN_IMAGE_SIDE) {
    return {
      focus: 0,
      exposure: 0,
      clippedRatio: 0,
      visibleRatio: 0,
      focusOk: false,
      brightnessOk: false,
      fieldOk: false,
      issues: [`Capture at least ${MIN_IMAGE_SIDE} × ${MIN_IMAGE_SIDE} pixels.`],
    };
  }
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = SAMPLE_SIZE;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Image quality checks are unavailable in this browser.');
  ctx.drawImage(image, 0, 0, SAMPLE_SIZE, SAMPLE_SIZE);
  const rgba = ctx.getImageData(0, 0, SAMPLE_SIZE, SAMPLE_SIZE).data;
  const gray = new Float32Array(SAMPLE_SIZE * SAMPLE_SIZE);
  let visible = 0;
  let brightness = 0;
  let clipped = 0;
  for (let i = 0; i < gray.length; i++) {
    const offset = 4 * i;
    const luminance = 0.299 * rgba[offset] + 0.587 * rgba[offset + 1] + 0.114 * rgba[offset + 2];
    gray[i] = luminance;
    if (luminance > BACKGROUND_LUMINANCE) {
      visible++;
      brightness += luminance;
      if (luminance > CLIPPED_LUMINANCE) clipped++;
    }
  }
  const focus = measureFocus(gray);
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
