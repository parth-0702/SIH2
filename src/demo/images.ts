import type { Quality } from './domain';
export async function loadImage(src: string) { const image = new Image(); image.src = src; await image.decode(); return image; }
export async function readUpload(file: File) {
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) throw new Error('Choose a JPEG, PNG or WebP image.');
  if (file.size > 15 * 1024 * 1024) throw new Error('Image exceeds 15 MB. Choose a smaller image.');
  const url = URL.createObjectURL(file);
  try {
    const image = await loadImage(url);
    if (image.width < 128 || image.height < 128) throw new Error('Image must be at least 128 × 128 pixels.');
    if (image.width * image.height > 25_000_000) throw new Error('Image exceeds 25 megapixels.');
    return await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(new Error('Could not read image.'));
      reader.readAsDataURL(file);
    });
  } finally { URL.revokeObjectURL(url); }
}
export async function assess(src: string): Promise<Quality> {
  const image = await loadImage(src), size = 256; const canvas = document.createElement('canvas'); canvas.width = canvas.height = size;
  const c = canvas.getContext('2d')!; c.drawImage(image, 0, 0, size, size); const data = c.getImageData(0, 0, size, size).data;
  const gray = new Float32Array(size * size); let count = 0, total = 0, clipped = 0, red = 0;
  for (let i = 0; i < gray.length; i++) { gray[i] = .299 * data[i * 4] + .587 * data[i * 4 + 1] + .114 * data[i * 4 + 2]; if (gray[i] > 18) { count++; total += gray[i]; if (gray[i] > 245) clipped++; if (data[i * 4] > data[i * 4 + 1] * 1.1 && data[i * 4] > data[i * 4 + 2] * 1.1) red++; } }
  let lap = 0, lap2 = 0, n = 0;
  for (let y = 1; y < size - 1; y++) for (let x = 1; x < size - 1; x++) { const i = y * size + x; if (gray[i] <= 18) continue; const v = 4 * gray[i] - gray[i - 1] - gray[i + 1] - gray[i - size] - gray[i + size]; lap += v; lap2 += v * v; n++; }
  const focus = Math.round(Math.min(100, Math.sqrt(Math.max(0, lap2 / (n || 1) - (lap / (n || 1)) ** 2)) * 7));
  const illumination = Math.round(Math.max(0, 100 - Math.abs(total / (count || 1) - 115) * .85 - clipped / (count || 1) * 100));
  const field = Math.round(Math.min(100, count / gray.length / .65 * 100));
  const score = Math.round((focus + illumination + field) / 3);
  const status = focus < 15 || illumination < 25 || field < 25 || red / (count || 1) < .2 ? 'ungradeable' : focus < 45 || illumination < 60 || field < 65 ? 'borderline' : 'adequate';
  const feedback = []; if (focus < 45) feedback.push('Refocus the camera and keep the eye steady.'); if (illumination < 60) feedback.push('Adjust illumination and avoid glare.'); if (field < 25) feedback.push('Image is not gradable because retinal field of view is insufficient. Please recapture with the camera centred and the retina filling the field.'); else if (field < 65) feedback.push('Centre the retina and capture the full field.'); if (red / (count || 1) < .2) feedback.push('Image does not resemble a colour fundus photograph.');
  return { focus, illumination, field, score, status, feedback };
}
// Tile-based clipped histogram equalization, illumination normalization and 3×3 denoising.
// Engineering demonstration; thresholds are not clinically validated.
export async function enhance(src: string) {
  const image = await loadImage(src); const canvas = document.createElement('canvas'); canvas.width = canvas.height = 512;
  const c = canvas.getContext('2d')!; c.drawImage(image, 0, 0, 512, 512); const frame = c.getImageData(0, 0, 512, 512); const original = new Uint8ClampedArray(frame.data);
  const luminance = new Float32Array(512 * 512);
  for (let y = 0; y < 512; y++) for (let x = 0; x < 512; x++) { let sum = 0, count = 0; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const k = (Math.max(0, Math.min(511, y + dy)) * 512 + Math.max(0, Math.min(511, x + dx))) * 4; sum += .299 * original[k] + .587 * original[k + 1] + .114 * original[k + 2]; count++; } luminance[y * 512 + x] = sum / count; }
  const maps: number[][] = [];
  for (let ty = 0; ty < 8; ty++) for (let tx = 0; tx < 8; tx++) { const hist = Array(256).fill(0) as number[]; let mean = 0;
    for (let y = ty * 64; y < (ty + 1) * 64; y++) for (let x = tx * 64; x < (tx + 1) * 64; x++) { const v = luminance[y * 512 + x]; hist[Math.round(v)]++; mean += v; }
    let excess = 0; for (let i = 0; i < 256; i++) { excess += Math.max(0, hist[i] - 32); hist[i] = Math.min(hist[i], 32); }
    let cumulative = 0; maps.push(hist.map((n, v) => { cumulative += n + excess / 256; return Math.max(0, Math.min(255, .55 * v + .3 * cumulative / 4096 * 255 + .15 * (v + 110 - mean / 4096))); }));
  }
  for (let y = 0; y < 512; y++) for (let x = 0; x < 512; x++) { const i = y * 512 + x, v = Math.round(luminance[i]); const gx = Math.max(0, Math.min(7, x / 64 - .5)), gy = Math.max(0, Math.min(7, y / 64 - .5)), x0 = Math.floor(gx), y0 = Math.floor(gy), fx = gx - x0, fy = gy - y0;
    const top = maps[y0 * 8 + x0][v] * (1 - fx) + maps[y0 * 8 + Math.min(7, x0 + 1)][v] * fx; const bottom = maps[Math.min(7, y0 + 1) * 8 + x0][v] * (1 - fx) + maps[Math.min(7, y0 + 1) * 8 + Math.min(7, x0 + 1)][v] * fx;
    const gain = v < 15 ? 1 : (top * (1 - fy) + bottom * fy) / Math.max(1, v); for (let channel = 0; channel < 3; channel++) frame.data[i * 4 + channel] = original[i * 4 + channel] * gain;
  }
  c.putImageData(frame, 0, 0);
  // Restore the source aspect ratio so computed masks align with the original.
  const output = document.createElement('canvas');
  output.width = image.width; output.height = image.height;
  output.getContext('2d')!.drawImage(canvas, 0, 0, output.width, output.height);
  return output.toDataURL('image/jpeg', .85);
}
