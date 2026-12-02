"""Takes the cracks out of the road texture (ph_road_col/nrm/rgh in game/tex): the asphalt repeats many times across a street,
and a crack repeated in the same place on every repeat reads as a pattern. The grain stays; the texture stays seamless.
usage: python tools/clean_road.py game/tex   (run after convert_polyhaven.py)"""
import sys, os, numpy as np, cv2
D = sys.argv[1]
def rd(n, flag=cv2.IMREAD_COLOR): return cv2.imread(os.path.join(D, n), flag)
col = rd('ph_road_col.jpg'); n = col.shape[0]
L = cv2.cvtColor(col, cv2.COLOR_BGR2GRAY).astype(np.float32)
t3 = lambda a: np.tile(a, (3, 3) + ((1,) if a.ndim == 3 else ()))      # work on a 3x3 tiling so the edges stay seamless
bg = cv2.medianBlur(t3(L).astype(np.uint8), 81)[n:2*n, n:2*n].astype(np.float32)
dark = bg - L
mask = (dark > 16).astype(np.uint8)
# keep only long thin dark features (cracks), not single dark grains
num, lab, st, _ = cv2.connectedComponentsWithStats(t3(mask), 8)
big = np.zeros(num, np.uint8); big[1:] = (np.maximum(st[1:, 2], st[1:, 3]) > n / 60)
mask = big[lab][n:2*n, n:2*n]
mask = cv2.dilate(mask, np.ones((13, 13), np.uint8))
print('crack pixels', round(mask.mean() * 100, 2), '%')
def fill(img, m):
    big = t3(img); mm = t3(m)
    out = cv2.inpaint(big, mm, 6, cv2.INPAINT_TELEA)[n:2*n, n:2*n]
    # inpainting is smooth: put back grain borrowed from a shifted copy so the filled strips are not blurry lines
    sh = np.roll(np.roll(img, n // 3, 0), n // 5, 1).astype(np.float32)
    shb = cv2.GaussianBlur(sh, (0, 0), 6)
    o = out.astype(np.float32) + (sh - shb) * (1 if img.ndim == 2 else 1)
    mf = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2); mf = mf[..., None] if img.ndim == 3 else mf
    return np.clip(img.astype(np.float32) * (1 - mf) + o * mf, 0, 255).astype(np.uint8)
cv2.imwrite(os.path.join(D, 'ph_road_col.jpg'), fill(col, mask), [cv2.IMWRITE_JPEG_QUALITY, 88, cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
nrm = rd('ph_road_nrm.jpg')
if nrm is not None:
    m2 = cv2.resize(mask, (nrm.shape[1], nrm.shape[0]), interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(os.path.join(D, 'ph_road_nrm.jpg'), fill(nrm, m2), [cv2.IMWRITE_JPEG_QUALITY, 90, cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
rgh = rd('ph_road_rgh.jpg', cv2.IMREAD_GRAYSCALE)
if rgh is not None:
    m3 = cv2.resize(mask, (rgh.shape[1], rgh.shape[0]), interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(os.path.join(D, 'ph_road_rgh.jpg'), fill(rgh, m3), [cv2.IMWRITE_JPEG_QUALITY, 88])
print('road texture cleaned')
