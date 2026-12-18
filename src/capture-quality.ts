const size = 256;

// Capture guidance based on the focus and visible-field measures in services/ml/quality.py.
// The server remains responsible for the final image-quality gate.
export function assessCapture(image: ImageBitmap): string[] {
  if (Math.min(image.width, image.height) < 128) return ['Capture at least 128 × 128 pixels.'];
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Image quality checks are unavailable in this browser.');
  ctx.drawImage(image, 0, 0, size, size);
  const rgba = ctx.getImageData(0, 0, size, size).data;
  const gray = new Float32Array(size * size);
  let visible = 0, brightness = 0, clipped = 0;
  for (let i = 0; i < gray.length; i++) {
    const lum = gray[i] = .299 * rgba[4 * i] + .587 * rgba[4 * i + 1] + .114 * rgba[4 * i + 2];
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
  const issues = [];
  if (focus < 15 / 7) issues.push('Too blurry. Refocus the camera and hold it steady.');
  if (exposure < 40) issues.push('Too dark. Adjust the illumination.');
  if (exposure > 220 || clipped / Math.max(visible, 1) > .25) issues.push('Too bright or too much glare. Reduce the illumination.');
  if (visible / gray.length < .65 * .25) issues.push('Too little of the retinal field is visible. Centre and capture the full field.');
  return issues;
}
