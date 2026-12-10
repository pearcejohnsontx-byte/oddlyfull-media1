import subprocess, sys, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 12
FONT = sys.argv[1]
OUT = sys.argv[2]

beats = [
    (0.3, "POV: you find a glass strawberry"),
    (3.3, "it's almost too pretty to cut"),
    (6.3, "...so you cut it anyway"),
    (9.2, "follow for the crunch"),
]
BEAT_LEN = 2.9

font = ImageFont.truetype(FONT, 84)

# --- background gradients (built once, uint8)
ys = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
pink = np.array([200, 170, 255], np.float32)   # BGR-ish pastel pink
mint = np.array([200, 245, 190], np.float32)
A = (pink * (1 - ys) + mint * ys) * np.ones((1, W, 1), np.float32)
B = (mint * (1 - ys) + pink * ys) * np.ones((1, W, 1), np.float32)
A = A.astype(np.uint8)
B = B.astype(np.uint8)

# --- strawberry layer drawn at 2x then downscaled (antialiased)
S = 2
bw, bh = 640, 820
layer = np.zeros((bh * S, bw * S, 3), np.uint8)
mask = np.zeros((bh * S, bw * S), np.uint8)
cx, cy = bw * S // 2, int(bh * S * 0.58)
pts = []
for a in np.linspace(0, math.pi, 120):
    x = cx + int(math.cos(a) * 250 * S)
    y = cy - int(math.sin(a) * 120 * S) + 0
    pts.append((x, y))
for a in np.linspace(0, math.pi, 160):
    x = cx - int(math.cos(a) * 250 * S * (1 - 0.0))
    y = cy + int(math.sin(a) * 330 * S * (1 - 0.55 * (abs(math.cos(a)))**3))
    pts.append((x, y))
poly = np.array(pts, np.int32)
cv2.fillPoly(mask, [poly], 255, lineType=cv2.LINE_AA)
cv2.fillPoly(layer, [poly], (90, 70, 235), lineType=cv2.LINE_AA)   # glassy red
inner = (poly - [cx, cy]) * 0.86 + [cx, cy]
cv2.fillPoly(layer, [inner.astype(np.int32)], (140, 120, 250), lineType=cv2.LINE_AA)
rng = np.random.default_rng(3)
for _ in range(34):
    sx = rng.integers(cx - 190 * S, cx + 190 * S)
    sy = rng.integers(cy - 40 * S, cy + 260 * S)
    if cv2.pointPolygonTest(inner.astype(np.int32), (int(sx), int(sy)), False) > 40:
        cv2.ellipse(layer, (int(sx), int(sy)), (7 * S, 11 * S), 0, 0, 360, (190, 235, 255), -1, cv2.LINE_AA)
# leaves
for ang in (-60, -20, 20, 60):
    cv2.ellipse(layer, (cx, cy - 110 * S), (90 * S, 28 * S), ang + 90 if False else ang, 0, 360, (90, 190, 90), -1, cv2.LINE_AA)
    cv2.ellipse(mask, (cx, cy - 110 * S), (90 * S, 28 * S), ang, 0, 360, 255, -1, cv2.LINE_AA)
# highlight
cv2.ellipse(layer, (cx - 110 * S, cy + 40 * S), (26 * S, 110 * S), 20, 0, 360, (255, 255, 255), -1, cv2.LINE_AA)
layer = cv2.resize(layer, (bw, bh), interpolation=cv2.INTER_AREA)
mask = cv2.resize(mask, (bw, bh), interpolation=cv2.INTER_AREA)
mask3 = (mask[:, :, None].astype(np.uint16))
X0, Y0 = (W - bw) // 2, 960


def blit(frame, lyr, msk3, x, y):
    h, w = lyr.shape[:2]
    if x < 0 or y < 0 or x + w > W or y + h > H:
        return
    roi = frame[y:y + h, x:x + w]
    roi[:] = ((roi.astype(np.uint16) * (255 - msk3) + lyr.astype(np.uint16) * msk3) // 255).astype(np.uint8)


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def wrap(text, maxw):
    words, lines, cur = text.split(), [], ""
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for w_ in words:
        test = (cur + " " + w_).strip()
        if dummy.textlength(test, font=font) <= maxw:
            cur = test
        else:
            lines.append(cur)
            cur = w_
    lines.append(cur)
    return lines


cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
       "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
       "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

BAND_Y0, BAND_Y1 = 330, 850
for i in range(FPS * DUR):
    t = i / FPS
    k = 0.5 + 0.5 * math.sin(2 * math.pi * t / 6.0)
    frame = cv2.addWeighted(A, 1 - k, B, k, 0)

    # strawberry: whole, then cut and slide apart at 6.6s
    cut_t = 6.6
    wob = int(8 * math.sin(2 * math.pi * t / 2.0))
    if t < cut_t:
        blit(frame, layer, mask3, X0, Y0 + wob)
    else:
        d = int(90 * ease((t - cut_t) / 0.9))
        half = bw // 2
        L, Lm = layer[:, :half], mask3[:, :half]
        R, Rm = layer[:, half:], mask3[:, half:]
        # pale cut faces
        Lc = L.copy(); Lc[:, -14:] = (235, 225, 255)
        Rc = R.copy(); Rc[:, :14] = (235, 225, 255)
        blit(frame, Lc, Lm, X0 - d, Y0 + wob)
        blit(frame, Rc, Rm, X0 + half + d, Y0 + wob)
        if t < cut_t + 0.25:   # knife flash
            a = 1 - (t - cut_t) / 0.25
            cv2.line(frame, (W // 2, Y0 - 40), (W // 2, Y0 + bh), (255, 255, 255), 10, cv2.LINE_AA)
            frame[:] = cv2.addWeighted(frame, 1, np.full_like(frame, 255), 0.12 * a, 0)

    # captions with typing + fade
    for (t0, text) in beats:
        if t0 <= t < t0 + BEAT_LEN:
            lt = t - t0
            n = int(len(text) * min(1.0, lt / 1.1))
            alpha = min(1.0, lt / 0.2, (BEAT_LEN - lt) / 0.3)
            band = Image.new("RGBA", (W, BAND_Y1 - BAND_Y0), (0, 0, 0, 0))
            dr = ImageDraw.Draw(band)
            lines = wrap(text, W - 160)
            full_lines = wrap(text, W - 160)
            shown = text[:n]
            # re-wrap shown text using full-text line breaks
            out, used = [], 0
            for ln in full_lines:
                seg = shown[used:used + len(ln) + 1].strip()
                out.append(seg)
                used += len(ln) + 1
            y = 60
            for ln in out:
                tw = dr.textlength(ln, font=font)
                dr.text(((W - tw) / 2 + 4, y + 5), ln, font=font, fill=(60, 40, 90, 140))
                dr.text(((W - tw) / 2, y), ln, font=font, fill=(255, 255, 255, 255),
                        stroke_width=4, stroke_fill=(120, 70, 160, 255))
                y += 110
            arr = np.array(band)
            a = (arr[:, :, 3:4].astype(np.float32) / 255.0) * alpha
            roi = frame[BAND_Y0:BAND_Y1]
            rgb = arr[:, :, 2::-1].astype(np.float32)  # RGB -> BGR
            roi[:] = (roi.astype(np.float32) * (1 - a) + rgb * a).astype(np.uint8)

    # progress bar
    cv2.rectangle(frame, (0, H - 14), (int(W * t / DUR), H), (255, 255, 255), -1)
    proc.stdin.write(frame.tobytes())

proc.stdin.close()
proc.wait()
