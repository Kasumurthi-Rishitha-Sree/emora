/**
 * Facial-expression analysis on the user's own device (face-browser-v1).
 *
 * The same model the server uses (trpakov/vit-face-expression, ONNX) runs in the browser with
 * Transformers.js; MediaPipe's BlazeFace finds the face. Only the resulting numbers are sent to
 * EMORA, never the camera image. The quality gates match the server exactly:
 *   too dark   mean brightness < 40 (0-255)
 *   too small  face shorter side < 60 px (on the same 480 px wide frame the server would get)
 *   too blurry variance of the Laplacian of the face < 15
 * If the model files are not installed (backend/scripts/prepare_browser_face_model.py), load() returns
 * false and the app keeps sending frames to the server as before.
 */

const BASE = '/models/face';
const MIN_BRIGHTNESS = 40;
const MIN_FACE_PX = 60;
const MIN_SHARPNESS = 15;
export const LOCAL_FACE_VERSION = 'vit-face-expression-onnx-browser';

type Classifier = (img: unknown, opts: { top_k: number | null }) => Promise<{ label: string; score: number }[]>;
type Detector = { detect: (img: HTMLCanvasElement) => { detections: { boundingBox?: { originX: number; originY: number; width: number; height: number } }[] } };

export interface LocalFaceResult {
  status: 'ok' | 'no_face' | 'low_quality' | 'error';
  probabilities?: Record<string, number>;
  quality: Record<string, number>;
  message?: string;
}

let loading: Promise<boolean> | null = null;
let classifier: Classifier | null = null;
let detector: Detector | null = null;
let toRawImage: ((c: HTMLCanvasElement) => unknown) | null = null;

/** Loads the detector and the model once. Resolves false (never throws) when the files are not installed. */
export const loadLocalFace = (): Promise<boolean> => {
  if (!loading) {
    loading = (async () => {
      try {
        const info = await fetch(`${BASE}/info.json`, { cache: 'no-store' });
        if (!info.ok) return false;
        const { dtype } = (await info.json()) as { dtype?: string };
        const vision = await import('@mediapipe/tasks-vision');
        const files = await vision.FilesetResolver.forVisionTasks('/mediapipe/wasm');
        detector = (await vision.FaceDetector.createFromOptions(files, {
          baseOptions: { modelAssetPath: `${BASE}/blaze_face_short_range.tflite` },
          runningMode: 'IMAGE',
          minDetectionConfidence: 0.5,
        })) as unknown as Detector;
        const tf = await import('@huggingface/transformers');
        tf.env.allowRemoteModels = false;
        tf.env.allowLocalModels = true;
        tf.env.localModelPath = `${BASE}/`;
        classifier = (await tf.pipeline('image-classification', 'vit-face-expression', {
          dtype: dtype === 'q8' ? 'q8' : 'fp32',
        })) as unknown as Classifier;
        toRawImage = (c) => tf.RawImage.fromCanvas(c);
        return true;
      } catch (err) {
        console.warn('[EMORA] browser face model unavailable, using the server:', err);
        return false;
      }
    })();
  }
  return loading;
};

const gray = (d: Uint8ClampedArray, i: number) => 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];

/** Mean brightness 0-255 of the whole frame (same as the server's grayscale mean). */
export const brightness = (img: ImageData): number => {
  const d = img.data;
  let sum = 0;
  for (let i = 0; i < d.length; i += 4) sum += gray(d, i);
  return sum / (d.length / 4);
};

/** Variance of the 4-neighbour Laplacian over the grayscale image (OpenCV's Laplacian with ksize=1). */
export const sharpness = (img: ImageData): number => {
  const { width: w, height: h, data: d } = img;
  if (w < 3 || h < 3) return 0;
  const g = new Float32Array(w * h);
  for (let p = 0; p < w * h; p++) g[p] = gray(d, p * 4);
  let sum = 0;
  let sq = 0;
  let n = 0;
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const p = y * w + x;
      const v = g[p - 1] + g[p + 1] + g[p - w] + g[p + w] - 4 * g[p];
      sum += v;
      sq += v * v;
      n++;
    }
  }
  const mean = sum / n;
  return sq / n - mean * mean;
};

/** Analyses one 480 px wide JPEG frame (the same frame the server would receive). */
export const analyseLocally = async (blob: Blob): Promise<LocalFaceResult> => {
  if (!classifier || !detector || !toRawImage) return { status: 'error', quality: {}, message: 'Browser model not loaded.' };
  const bmp = await createImageBitmap(blob);
  const canvas = document.createElement('canvas');
  canvas.width = bmp.width;
  canvas.height = bmp.height;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return { status: 'error', quality: {}, message: 'Canvas unavailable.' };
  ctx.drawImage(bmp, 0, 0);
  bmp.close();
  const quality: Record<string, number> = { brightness: Math.round(brightness(ctx.getImageData(0, 0, canvas.width, canvas.height)) * 10) / 10 };
  if (quality.brightness < MIN_BRIGHTNESS) return { status: 'low_quality', quality, message: 'Too dark to see your face clearly.' };

  const faces = detector.detect(canvas).detections.map((f) => f.boundingBox).filter((b): b is NonNullable<typeof b> => !!b);
  quality.faces_detected = faces.length;
  if (!faces.length) return { status: 'no_face', quality, message: 'No face detected in the frame.' };
  const box = faces.reduce((a, b) => (b.width * b.height > a.width * a.height ? b : a));
  const x = Math.max(0, Math.round(box.originX));
  const y = Math.max(0, Math.round(box.originY));
  const w = Math.min(canvas.width - x, Math.round(box.width));
  const h = Math.min(canvas.height - y, Math.round(box.height));
  quality.face_px = Math.min(w, h);
  if (quality.face_px < MIN_FACE_PX) return { status: 'low_quality', quality, message: 'Face is too small; move closer to the camera.' };
  quality.sharpness = Math.round(sharpness(ctx.getImageData(x, y, w, h)) * 10) / 10;
  if (quality.sharpness < MIN_SHARPNESS) return { status: 'low_quality', quality, message: 'Image is too blurry.' };

  const crop = document.createElement('canvas');
  crop.width = w;
  crop.height = h;
  crop.getContext('2d')?.drawImage(canvas, x, y, w, h, 0, 0, w, h);
  try {
    const out = await classifier(toRawImage(crop), { top_k: null });
    const probabilities: Record<string, number> = {};
    for (const { label, score } of out) probabilities[label.toLowerCase()] = score;
    return { status: 'ok', probabilities, quality };
  } catch {
    return { status: 'error', quality, message: 'Facial-expression inference failed.' };
  }
};
