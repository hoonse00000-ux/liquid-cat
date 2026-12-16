# Contact sheets of waveform + log-frequency spectrogram for the WAVs in work/sfx/wav.
# Run with Blender's Python:  python.exe -I spec.py [pattern ...]
# Writes work/sfx/png/sheetN.png (3 columns x 4 rows, labelled tiles).
import os, sys, glob, wave, struct, zlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WAV = os.path.join(HERE, 'wav')
OUT = os.path.join(HERE, 'png')
os.makedirs(OUT, exist_ok=True)

TW, SH, WH, LH = 320, 150, 46, 14      # tile width, spectrogram h, waveform h, label h
COLS, ROWS = 3, 4
FMIN = 40.0

# 3x5 bitmap font
FONT = {
 'a':'010101111101101','b':'110101110101110','c':'011100100100011','d':'110101101101110','e':'111100110100111',
 'f':'111100110100100','g':'011100101101011','h':'101101111101101','i':'111010010010111','j':'001001001101010',
 'k':'101101110101101','l':'100100100100111','m':'101111111101101','n':'110101101101101','o':'010101101101010',
 'p':'110101110100100','q':'010101101110011','r':'110101110101101','s':'011100010001110','t':'111010010010010',
 'u':'101101101101111','v':'101101101101010','w':'101101111111101','x':'101101010101101','y':'101101010010010',
 'z':'111001010100111','0':'111101101101111','1':'010110010010111','2':'110001010100111','3':'110001010001110',
 '4':'101101111001001','5':'111100110001110','6':'011100111101111','7':'111001010010010','8':'111101111101111',
 '9':'111101111001110','_':'000000000000111','.':'000000000000010','s ':'000000000000000','-':'000000111000000',
 ' ':'000000000000000','k ':'000000000000000','/':'001001010100100',':':'000010000010000',
}

def text(img, x, y, s, col, sc=2):
    for ch in s.lower():
        g = FONT.get(ch, FONT[' '])
        for r in range(5):
            for c in range(3):
                if g[r * 3 + c] == '1':
                    img[y + r * sc:y + (r + 1) * sc, x + c * sc:x + (c + 1) * sc] = col
        x += 4 * sc

def cmap(v):
    # v in 0..1 -> magma-like RGB
    stops = np.array([[0, 0, 4], [40, 11, 84], [101, 21, 110], [159, 42, 99], [212, 72, 66], [245, 125, 21], [250, 193, 39], [252, 255, 164]], float)
    x = np.clip(v, 0, 1) * (len(stops) - 1)
    i = np.minimum(np.floor(x).astype(int), len(stops) - 2)
    f = (x - i)[..., None]
    return (stops[i] * (1 - f) + stops[i + 1] * f).astype(np.uint8)

def readwav(p):
    with wave.open(p, 'rb') as w:
        sr, n = w.getframerate(), w.getnframes()
        d = np.frombuffer(w.readframes(n), dtype='<i2').astype(np.float32) / 32768.0
    return d, sr

def tile(name, d, sr):
    img = np.zeros((LH + WH + SH, TW, 3), np.uint8)
    img[:] = (18, 18, 22)
    dur = len(d) / sr
    pk = np.max(np.abs(d)) + 1e-12
    rms = np.sqrt(np.mean(d * d)) + 1e-12
    text(img, 2, 2, '%s %.2fs pk%.1f' % (name, dur, 20 * np.log10(pk)), (230, 230, 230))
    # waveform: min/max per column, scaled to full height (absolute: 0 dBFS = full)
    span = max(dur, 0.05)
    cols = np.arange(TW)
    i0 = (cols * span / TW * sr).astype(int)
    i1 = ((cols + 1) * span / TW * sr).astype(int)
    mid = LH + WH // 2
    img[mid, :] = (60, 60, 70)
    for c in range(TW):
        a, b = i0[c], max(i1[c], i0[c] + 1)
        if a >= len(d):
            break
        seg = d[a:min(b, len(d))]
        lo, hi = seg.min(), seg.max()
        y0 = int(mid - hi * (WH // 2 - 1)); y1 = int(mid - lo * (WH // 2 - 1))
        img[y0:y1 + 1, c] = (120, 200, 255)
    # spectrogram: STFT, log-frequency rows
    nfft = 1024 if dur > 0.6 else (512 if dur > 0.12 else 256)
    win = np.hanning(nfft).astype(np.float32)
    pad = np.concatenate([np.zeros(nfft // 2, np.float32), d, np.zeros(nfft + int(span * sr), np.float32)])
    centers = (cols + 0.5) * span / TW * sr
    frames = np.stack([pad[int(cc):int(cc) + nfft] * win for cc in centers])
    S = np.abs(np.fft.rfft(frames, axis=1)) + 1e-9
    S = 20 * np.log10(S / (np.sum(win) / 2))
    fbin = np.fft.rfftfreq(nfft, 1 / sr)
    fmax = sr / 2
    rows = np.arange(SH)
    fr = FMIN * (fmax / FMIN) ** (1 - (rows + 0.5) / SH)      # top = high
    idx = np.clip(np.searchsorted(fbin, fr), 1, len(fbin) - 1)
    M = S[:, idx].T                                            # SH x TW
    M[:, centers > len(d) + nfft // 2] = -200
    v = (M + 90) / 90                                          # -90..0 dBFS
    img[LH + WH:, :] = cmap(v)
    # frequency grid ticks: 100, 1k, 10k
    for f, lab in ((100, '100'), (1000, '1k'), (10000, '10k')):
        if f < fmax:
            y = LH + WH + int(SH * (1 - np.log(f / FMIN) / np.log(fmax / FMIN)))
            img[y, :6] = (255, 255, 255)
            text(img, 8, max(LH + WH, y - 5), lab, (200, 200, 200), 1)
    return img

def png(path, img):
    h, w, _ = img.shape
    raw = b''.join(b'\x00' + img[y].tobytes() for y in range(h))
    def chunk(t, data):
        c = struct.pack('>I', len(data)) + t + data
        return c + struct.pack('>I', zlib.crc32(t + data) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

def main():
    pats = sys.argv[1:] or ['*_0']
    files = []
    for p in pats:
        files += sorted(glob.glob(os.path.join(WAV, p + '.wav')), key=lambda s: os.path.getmtime(s))
    seen = set(); files = [f for f in files if not (f in seen or seen.add(f))]
    prefix = os.environ.get('SHEET', 'sheet')
    per = COLS * ROWS
    th = LH + WH + SH
    for s in range(0, len(files), per):
        sheet = np.full((ROWS * (th + 4), COLS * (TW + 4), 3), 40, np.uint8)
        for k, f in enumerate(files[s:s + per]):
            d, sr = readwav(f)
            t = tile(os.path.basename(f)[:-4], d, sr)
            r, c = divmod(k, COLS)
            sheet[r * (th + 4):r * (th + 4) + th, c * (TW + 4):c * (TW + 4) + TW] = t
        out = os.path.join(OUT, '%s%d.png' % (prefix, s // per + 1))
        png(out, sheet)
        print(out, [os.path.basename(f)[:-4] for f in files[s:s + per]])

main()
