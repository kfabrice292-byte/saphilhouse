import numpy as np, cv2, math, sys, os, subprocess, random
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

W, H, FPS = 1920, 1080, 30
DUR = 33.4
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(BASE_DIR, 'assets', 'fonts') + os.sep
LOGO = os.path.join(BASE_DIR, 'assets', 'logo.png')
_fc = {}


def F(wt, sz):
    k = (wt, sz)
    if k not in _fc:
        font_path = FD + 'Poppins-%s.ttf' % wt
        if not os.path.exists(font_path):
            # fallback
            font_path = os.path.join(r"C:\Windows\Fonts", "arial.ttf")
        _fc[k] = ImageFont.truetype(font_path, sz)
    return _fc[k]


INK = (29, 27, 23)
GOLD_L = [(0, (154, 106, 10)), (.5, (205, 163, 34)), (1, (246, 229, 90))]   # fonds sombres / cartes
GOLD_T = [(0, (138, 94, 8)), (.55, (184, 138, 20)), (1, (214, 170, 34))]    # texte sur crème

# ---------------------------------------------------------------- easing
def bez(x1, y1, x2, y2):
    def f(t):
        t = min(max(t, 0.0), 1.0)
        lo, hi, s = 0.0, 1.0, t
        for _ in range(22):
            x = 3 * (1 - s) ** 2 * s * x1 + 3 * (1 - s) * s ** 2 * x2 + s ** 3
            if x < t: lo = s
            else: hi = s
            s = (lo + hi) / 2
        return 3 * (1 - s) ** 2 * s * y1 + 3 * (1 - s) * s ** 2 * y2 + s ** 3
    return f


E_STD = bez(.4, 0, .2, 1)       # premium
E_IN = bez(.05, .7, .1, 1)      # entrées (décélération)
E_OUT = bez(.3, 0, 1, 1)        # sorties (accélération)


def tween(t, t0, t1, a, b, ease=E_STD):
    return a + (b - a) * ease((t - t0) / (t1 - t0))


def bump(t, t0, d):
    u = min(max((t - t0) / d, 0), 1)
    return math.sin(math.pi * u) ** 2

# ---------------------------------------------------------------- sprites (RGBA prémultiplié float32)
def lin_grad(w, h, stops, angle=0.0):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = math.radians(angle)
    t = xx * math.cos(a) + yy * math.sin(a)
    t = (t - t.min()) / (t.max() - t.min() + 1e-6)
    ts = [s[0] for s in stops]
    out = np.zeros((h, w, 3), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, ts, [s[1][c] for s in stops])
    return out


def sprite_from_mask(m, rgb):
    h, w = m.shape
    sp = np.zeros((h, w, 4), np.float32)
    if isinstance(rgb, tuple):
        col = np.array(rgb, np.float32)[None, None, :] / 255
    else:
        col = rgb / 255
    sp[..., :3] = col * m[..., None]
    sp[..., 3] = m
    return sp


def paste(dst, src, x, y):
    h, w = src.shape[:2]
    Hd, Wd = dst.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, Wd), min(y + h, Hd)
    if x1 <= x0 or y1 <= y0: return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    d = dst[y0:y1, x0:x1]
    dst[y0:y1, x0:x1] = s + d * (1 - s[..., 3:4])


def rr_mask(w, h, r, ss=3):
    m = Image.new('L', (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=r * ss, fill=255)
    return np.asarray(m.resize((w, h), Image.LANCZOS), np.float32) / 255


def with_shadow(sp, pad=90, blur=26, dy=22, op=.30, col=(70, 45, 10)):
    h, w = sp.shape[:2]
    out = np.zeros((h + 2 * pad, w + 2 * pad, 4), np.float32)
    a = np.zeros((h + 2 * pad, w + 2 * pad), np.float32)
    a[pad + dy:pad + dy + h, pad:pad + w] = sp[..., 3]
    a = cv2.GaussianBlur(a, (0, 0), blur) * op
    out[..., :3] = np.array(col, np.float32) / 255 * a[..., None]
    out[..., 3] = a
    paste(out, sp, pad, pad)
    return out


def rich_line(segs, pad=44):
    widths = [f.getlength(t) for t, f, _ in segs]
    asc = max(f.getmetrics()[0] for _, f, _ in segs)
    desc = max(f.getmetrics()[1] for _, f, _ in segs)
    w = int(sum(widths)) + 2 * pad + 4
    h = asc + desc + 2 * pad
    sp = np.zeros((h, w, 4), np.float32)
    x = pad
    for (t, f, fill), wd in zip(segs, widths):
        m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).text((x, pad + asc), t, font=f, fill=255, anchor='ls')
        m = np.asarray(m, np.float32) / 255
        if isinstance(fill, list):
            gw = int(wd) + 6
            col = np.zeros((h, w, 3), np.float32)
            g = lin_grad(gw, h, fill, 0)
            xe = min(x + gw, w)
            col[:, x:xe] = g[:, :xe - x]
            col[:, :x] = g[:, :1]
            col[:, xe:] = g[:, -1:]
            sp[..., :3] += col / 255 * m[..., None]
        else:
            sp[..., :3] += np.array(fill, np.float32)[None, None, :] / 255 * m[..., None]
        sp[..., 3] += m
        x += int(round(wd))
    sp[..., 3] = np.clip(sp[..., 3], 0, 1)
    return sp, (asc + desc)


def text_block(lines, align='left', lead=14, pad=44):
    parts = [rich_line(s, pad) for s in lines]
    wmax = max(p[0].shape[1] for p in parts)
    total = sum(p[1] for p in parts) + lead * (len(parts) - 1) + 2 * pad
    sp = np.zeros((total, wmax, 4), np.float32)
    y = 0
    for (s, lh) in parts:
        x = 0 if align == 'left' else (wmax - s.shape[1]) // 2
        paste(sp, s, x, y)
        y += lh + lead
    return sp


def soft_blob(size, rgb, strength=1.0, k=3.2):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    r = np.sqrt((xx - size / 2) ** 2 + (yy - size / 2) ** 2) / (size / 2)
    a = np.exp(-(r ** 2) * k) * strength
    a = np.clip(a, 0, 1)
    sp = np.zeros((size, size, 4), np.float32)
    sp[..., :3] = np.array(rgb, np.float32)[None, None, :] / 255 * a[..., None]
    sp[..., 3] = a
    return sp


# ---------------------------------------------------------------- icônes (masques)
def icon_mask(name, s):
    ss = 4
    S = s * ss
    m = Image.new('L', (S, S), 0)
    d = ImageDraw.Draw(m)
    p = lambda x, y: (x * S, y * S)
    lw = int(S * .075)
    if name == 'bolt':
        d.polygon([p(.60, .04), p(.24, .56), p(.47, .56), p(.38, .96), p(.78, .39), p(.55, .39)], fill=255)
    elif name == 'drop':
        d.ellipse([p(.22, .36), p(.78, .94)], fill=255)
        d.polygon([p(.5, .04), p(.255, .55), p(.745, .55)], fill=255)
    elif name == 'snow':
        for ang in (0, 60, 120):
            a = math.radians(ang)
            dx, dy = math.cos(a) * .46 * S, math.sin(a) * .46 * S
            d.line([(S / 2 - dx, S / 2 - dy), (S / 2 + dx, S / 2 + dy)], fill=255, width=lw)
            for sgn in (-1, 1):
                bx, by = S / 2 + sgn * dx * .66, S / 2 + sgn * dy * .66
                for da in (-35, 35):
                    b = a + math.radians(da) + (math.pi if sgn < 0 else 0)
                    d.line([(bx, by), (bx + math.cos(b) * .15 * S, by + math.sin(b) * .15 * S)], fill=255, width=int(lw * .8))
    elif name == 'wifi':
        cx, cy = S / 2, S * .84
        for r in (.62, .42, .22):
            R = r * S
            d.arc([cx - R, cy - R, cx + R, cy + R], 228, 312, fill=255, width=lw)
        d.ellipse([cx - S * .06, cy - S * .06, cx + S * .06, cy + S * .06], fill=255)
    elif name == 'plane':
        pts = [(.5, .04), (.58, .34), (.96, .58), (.96, .70), (.58, .60), (.55, .83), (.72, .93), (.72, .98),
               (.5, .93), (.28, .98), (.28, .93), (.45, .83), (.42, .60), (.04, .70), (.04, .58), (.42, .34)]
        d.polygon([p(*q) for q in pts], fill=255)
    elif name == 'check':
        d.line([p(.18, .54), p(.42, .76), p(.84, .26)], fill=255, width=int(S * .12), joint='curve')
    elif name == 'bell':
        d.pieslice([p(.2, .14), p(.8, .74)], 180, 360, fill=255)
        d.polygon([p(.2, .44), p(.8, .44), p(.88, .78), p(.12, .78)], fill=255)
        d.ellipse([p(.4, .78), p(.6, .96)], fill=255)
        d.ellipse([p(.44, .05), p(.56, .17)], fill=255)
    return np.asarray(m.resize((s, s), Image.LANCZOS), np.float32) / 255


def icon_sprite(name, s, stops=GOLD_L, rgb=None):
    m = icon_mask(name, s)
    col = lin_grad(s, s, stops, 45) if rgb is None else rgb
    return sprite_from_mask(m, col)


# ---------------------------------------------------------------- cartes & éléments
def house_art(w, h, dark=False):
    ss = 3
    def draw(width, off=(0, 0), chimney=True):
        m = Image.new('L', (w * ss, h * ss), 0)
        d = ImageDraw.Draw(m)
        s = lambda px, py: ((px + off[0]) * w * ss, (py + off[1]) * h * ss)
        wd = int(width * w * ss)
        d.line([s(.10, .46), s(.5, .12), s(.90, .46)], fill=255, width=wd, joint='curve')
        d.line([s(.19, .40), s(.19, .90), s(.81, .90), s(.81, .40)], fill=255, width=wd, joint='curve')
        if chimney:
            d.rectangle([*s(.27, .14), *s(.33, .30)], fill=255)
        return np.asarray(m.resize((w, h), Image.LANCZOS), np.float32) / 255
    sil = draw(.032, (.11, .10), False) * .55
    silver = sprite_from_mask(sil, lin_grad(w, h, [(0, (205, 205, 205)), (1, (110, 110, 110))], 0))
    gm = draw(.045)
    stops = GOLD_L if not dark else [(0, (60, 42, 6)), (1, (90, 64, 10))]
    gold = sprite_from_mask(gm, lin_grad(w, h, stops, 0))
    out = np.zeros((h, w, 4), np.float32)
    paste(out, silver, 0, 0)
    paste(out, gold, 0, 0)
    return out


def card_residence(w, h, variant='dark', label=('Dassasgo', 'Ouagadougou')):
    m = rr_mask(w, h, 40)
    if variant == 'dark':
        col = lin_grad(w, h, [(0, (36, 33, 28)), (1, (66, 52, 28))], 70)
        txt1, txt2 = (255, 255, 255), (232, 206, 120)
    else:
        col = lin_grad(w, h, [(0, (176, 126, 16)), (.55, (214, 172, 40)), (1, (248, 232, 110))], 60)
        txt1, txt2 = INK, (70, 50, 8)
    sp = sprite_from_mask(m, col)
    # filet doré intérieur
    if variant == 'dark':
        inner = np.zeros((h, w), np.float32)
        inner[3:h - 3, 3:w - 3] = rr_mask(w - 6, h - 6, 37)
        ring = np.clip(m - inner, 0, 1)
        paste(sp, sprite_from_mask(ring, lin_grad(w, h, GOLD_L, 30)), 0, 0)
    art = house_art(int(w * .86), int(w * .86), dark=(variant != 'dark'))
    paste(sp, art, int(w * .07), int(h * .06))
    l1, _ = rich_line([(label[0], F('Bold', 40), txt1)], 10)
    l2, _ = rich_line([(label[1], F('Medium', 27), txt2)], 10)
    paste(sp, l1, int(w * .08) - 4, h - 150)
    paste(sp, l2, int(w * .08) - 4, h - 96)
    # coins arrondis garantis : on remasque
    sp[..., :3] *= m[..., None]
    sp[..., 3] *= m
    return with_shadow(sp)


def card_feature(idx, icon, l1, l2, w=360, h=520):
    m = rr_mask(w, h, 36)
    col = lin_grad(w, h, [(0, (34, 31, 26)), (1, (58, 46, 26))], 70)
    sp = sprite_from_mask(m, col)
    inner = np.zeros((h, w), np.float32)
    inner[3:h - 3, 3:w - 3] = rr_mask(w - 6, h - 6, 33)
    paste(sp, sprite_from_mask(np.clip(m - inner, 0, 1), lin_grad(w, h, GOLD_L, 30)), 0, 0)
    # cercle icône
    cs = 190
    cm = np.zeros((cs, cs), np.float32)
    im = Image.new('L', (cs * 3, cs * 3), 0)
    dd = ImageDraw.Draw(im)
    dd.ellipse([6, 6, cs * 3 - 7, cs * 3 - 7], outline=255, width=9)
    ring = np.asarray(im.resize((cs, cs), Image.LANCZOS), np.float32) / 255
    paste(sp, sprite_from_mask(ring, lin_grad(cs, cs, GOLD_L, 45)), (w - cs) // 2, 70)
    fill = np.asarray(Image.new('L', (cs * 3, cs * 3), 0))
    im2 = Image.new('L', (cs * 3, cs * 3), 0)
    ImageDraw.Draw(im2).ellipse([30, 30, cs * 3 - 31, cs * 3 - 31], fill=255)
    f2 = np.asarray(im2.resize((cs, cs), Image.LANCZOS), np.float32) / 255 * .07
    paste(sp, sprite_from_mask(f2, (255, 255, 255)), (w - cs) // 2, 70)
    isz = 98
    paste(sp, icon_sprite(icon, isz), (w - isz) // 2, 70 + (cs - isz) // 2)
    # numéro
    n, _ = rich_line([('0%d' % idx, F('Medium', 24), (232, 206, 120))], 6)
    paste(sp, n, 30, 24)
    # textes
    a, _ = rich_line([(l1, F('Bold', 31), (255, 255, 255))], 10)
    b, _ = rich_line([(l2, F('Medium', 28), (232, 206, 120))], 10)
    paste(sp, a, (w - a.shape[1]) // 2, 330)
    paste(sp, b, (w - b.shape[1]) // 2, 378)
    ln = np.zeros((4, 90), np.float32) + 1
    paste(sp, sprite_from_mask(ln, lin_grad(90, 4, GOLD_L, 0)), (w - 90) // 2, h - 70)
    sp[..., :3] *= m[..., None]
    sp[..., 3] *= m
    return with_shadow(sp)


def card_airport(w=430, h=300):
    m = rr_mask(w, h, 38)
    col = lin_grad(w, h, [(0, (176, 126, 16)), (.55, (214, 172, 40)), (1, (248, 232, 110))], 55)
    sp = sprite_from_mask(m, col)
    paste(sp, icon_sprite('plane', 70, rgb=np.zeros((70, 70, 3), np.float32) + np.array(INK, np.float32)), w - 110, 34)
    a, _ = rich_line([('15 min', F('Bold', 100), INK)], 10)
    b, _ = rich_line([("de l'aéroport international", F('Medium', 28), (60, 44, 8))], 10)
    paste(sp, a, 28, 80)
    paste(sp, b, 28, 205)
    sp[..., :3] *= m[..., None]
    sp[..., 3] *= m
    return with_shadow(sp)


def chip(text):
    f = F('Medium', 28)
    tw = int(f.getlength(text))
    w, h = tw + 96, 66
    m = rr_mask(w, h, 33)
    sp = sprite_from_mask(m, (255, 252, 244))
    dm = Image.new('L', (60, 60), 0)
    ImageDraw.Draw(dm).ellipse([0, 0, 59, 59], fill=255)
    dot = np.asarray(dm.resize((18, 18), Image.LANCZOS), np.float32) / 255
    paste(sp, sprite_from_mask(dot, lin_grad(18, 18, GOLD_L, 45)), 28, 24)
    t, _ = rich_line([(text, f, INK)], 6)
    paste(sp, t, 58, 7)
    sp[..., :3] *= m[..., None]
    sp[..., 3] *= m
    return with_shadow(sp, pad=40, blur=14, dy=8, op=.22)


def bubble(text, side, maxw=262):
    f = F('Regular', 25)
    words, lines, cur = text.split(), [], ''
    for wd in words:
        test = (cur + ' ' + wd).strip()
        if f.getlength(test) <= maxw: cur = test
        else:
            lines.append(cur); cur = wd
    lines.append(cur)
    tw = int(max(f.getlength(l) for l in lines))
    pad, lh = 22, 34
    w, h = tw + 2 * pad, lh * len(lines) + 2 * pad - 4
    m = rr_mask(w, h, 26)
    if side == 'me':
        col = lin_grad(w, h, [(0, (212, 168, 32)), (1, (246, 218, 90))], 30)
    else:
        col = np.zeros((h, w, 3), np.float32) + 255
    sp = sprite_from_mask(m, col)
    tm = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(tm)
    for i, l in enumerate(lines):
        d.text((pad, pad - 4 + i * lh), l, font=f, fill=255)
    paste(sp, sprite_from_mask(np.asarray(tm, np.float32) / 255, INK), 0, 0)
    return with_shadow(sp, pad=30, blur=10, dy=5, op=.16)


def circle_logo(size):
    im = Image.open(LOGO).convert('RGBA').resize((size, size), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255
    a[..., :3] *= a[..., 3:4]
    return a


def phone_sprite(logo):
    pw, ph = 400, 820
    body = sprite_from_mask(rr_mask(pw, ph, 70), (20, 19, 16))
    sw, sh = 372, 792
    sm = rr_mask(sw, sh, 58)
    col = np.zeros((sh, sw, 3), np.float32) + np.array((246, 240, 226), np.float32)
    hg = lin_grad(sw, 128, [(0, (30, 28, 23)), (1, (56, 45, 25))], 20)
    col[:128] = hg
    scr = sprite_from_mask(sm, col)
    # barre de saisie
    ib = rr_mask(sw - 56, 64, 32)
    paste(scr, sprite_from_mask(ib, (255, 255, 255)), 28, sh - 100)
    pl, _ = rich_line([('Message', F('Regular', 24), (170, 160, 140))], 4)
    paste(scr, pl, 54, sh - 100 + 8)
    sb = rr_mask(46, 46, 23)
    paste(scr, sprite_from_mask(sb, lin_grad(46, 46, GOLD_L, 45)), sw - 28 - 56, sh - 100 + 9)
    # en-tête
    av = circle_logo(66)
    paste(scr, av, 26, 52)
    t1, _ = rich_line([('Saphil House', F('Bold', 29), (255, 255, 255))], 4)
    t2, _ = rich_line([('Conciergerie · en ligne', F('Regular', 20), (232, 206, 120))], 4)
    paste(scr, t1, 104, 48)
    paste(scr, t2, 104, 84)
    paste(body, scr, 14, 14)
    isl = sprite_from_mask(rr_mask(120, 34, 17), (6, 6, 5))
    paste(body, isl, 140, 28)
    return with_shadow(body, pad=90, blur=30, dy=28, op=.34)


def invoice_card(logo, w=520, h=700):
    m = rr_mask(w, h, 30)
    sp = sprite_from_mask(m, (255, 254, 250))
    paste(sp, circle_logo(92), 36, 34)
    t, _ = rich_line([('FACTURE', F('Bold', 34), GOLD_T)], 6)
    paste(sp, t, w - t.shape[1] - 30, 52)
    t2, _ = rich_line([('Saphil House · Ouagadougou', F('Regular', 21), (140, 128, 104))], 4)
    paste(sp, t2, 36, 142)
    sp[165:168, 36:w - 36] = np.array([232, 224, 205, 255], np.float32) / 255
    rows = [(250, 110), (190, 90), (270, 120), (210, 100), (240, 90)]
    y = 200
    for lw_, rw_ in rows:
        for (x, ww, c) in ((36, lw_, (236, 229, 211)), (w - 36 - rw_, rw_, (241, 235, 220))):
            bm = rr_mask(ww, 18, 9)
            paste(sp, sprite_from_mask(bm, c), x, y)
        y += 58
    sp[y + 6:y + 9, 36:w - 36] = np.array([232, 224, 205, 255], np.float32) / 255
    tb = rr_mask(210, 52, 26)
    paste(sp, sprite_from_mask(tb, lin_grad(210, 52, GOLD_L, 0)), w - 36 - 210, y + 30)
    lb = rr_mask(130, 18, 9)
    paste(sp, sprite_from_mask(lb, (214, 205, 184)), 36, y + 47)
    sp[..., :3] *= m[..., None]
    sp[..., 3] *= m
    return with_shadow(sp, pad=100, blur=34, dy=26, op=.30)


def stamp_sprite(size=210):
    ss = 3
    S = size * ss
    m = Image.new('L', (S, S), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([8, 8, S - 9, S - 9], outline=255, width=14)
    d.ellipse([40, 40, S - 41, S - 41], outline=255, width=5)
    ring = np.asarray(m.resize((size, size), Image.LANCZOS), np.float32) / 255
    sp = sprite_from_mask(ring, lin_grad(size, size, [(0, (150, 104, 10)), (1, (214, 172, 40))], 45))
    bgm = Image.new('L', (S, S), 0)
    ImageDraw.Draw(bgm).ellipse([46, 46, S - 47, S - 47], fill=255)
    bg = np.asarray(bgm.resize((size, size), Image.LANCZOS), np.float32) / 255 * .92
    under = sprite_from_mask(bg, (255, 252, 244))
    out = np.zeros_like(sp)
    paste(out, under, 0, 0)
    paste(out, sp, 0, 0)
    ck = icon_sprite('check', 66, stops=[(0, (150, 104, 10)), (1, (214, 172, 40))])
    paste(out, ck, (size - 66) // 2, 44)
    a, _ = rich_line([('OFFICIELLE', F('Bold', 22), (120, 84, 8))], 4)
    paste(out, a, (size - a.shape[1]) // 2, 124)
    return with_shadow(out, pad=40, blur=14, dy=10, op=.25)


def ring_sprite(R=300, th=3):
    S = R * 2 + 20
    ss = 3
    m = Image.new('L', (S * ss, S * ss), 0)
    ImageDraw.Draw(m).ellipse([10 * ss, 10 * ss, (S - 10) * ss, (S - 10) * ss], outline=255, width=th * ss)
    a = np.asarray(m.resize((S, S), Image.LANCZOS), np.float32) / 255
    return sprite_from_mask(a, (232, 196, 70))


def dot_sprite(rgb):
    return soft_blob(28, rgb, 1.0, 4.5)


# ---------------------------------------------------------------- compositing
def blit(cv, sp, cx, cy, scale=1.0, alpha=1.0, blur=0.0, rot=0.0):
    if alpha <= .003 or scale <= 0: return
    if blur > .6:
        sp = cv2.GaussianBlur(sp, (0, 0), blur)
    h, w = sp.shape[:2]
    a = math.radians(rot)
    ca, sa = math.cos(a) * scale, math.sin(a) * scale
    bw = int(math.ceil(abs(w * ca) + abs(h * sa))) + 4
    bh = int(math.ceil(abs(w * sa) + abs(h * ca))) + 4
    x0 = int(math.floor(cx - bw / 2))
    y0 = int(math.floor(cy - bh / 2))
    dcx, dcy = cx - x0, cy - y0
    M = np.array([[ca, sa, dcx - (ca * w / 2 + sa * h / 2)],
                  [-sa, ca, dcy - (-sa * w / 2 + ca * h / 2)]], np.float32)
    roi = cv2.warpAffine(sp, M, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + bw, W), min(y0 + bh, H)
    if X1 <= X0 or Y1 <= Y0: return
    r = roi[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
    d = cv[Y0:Y1, X0:X1]
    cv[Y0:Y1, X0:X1] = r[..., :3] * 255 * alpha + d * (1 - r[..., 3:4] * alpha)


def put(cv, sp, cx, cy, t, tin, tout, din=.8, dout=.45, dy=36, dx=0, blur=12, s0=.97, rot=0,
        amp=0, per=4.0, ph=0.0, mul=1.0, rot_in=0):
    if t < tin or t > tout + dout: return
    pin = E_IN((t - tin) / din)
    po = E_OUT((t - tout) / dout) if t > tout else 0.0
    a = pin * (1 - po)
    if a <= .002: return
    x = cx + (1 - pin) * dx
    y = cy + (1 - pin) * dy - po * dy * .6
    if amp: y += amp * math.sin(2 * math.pi * t / per + ph)
    b = (1 - pin) * blur + po * blur * .8
    sc = (s0 + (1 - s0) * pin) * (1 - .02 * po) * mul
    blit(cv, sp, x, y, sc, a, b, rot + (1 - pin) * rot_in)


# ---------------------------------------------------------------- assets
SP = {}


def build():
    print("Building procedural assets...")
    logo = circle_logo(400)
    SP['logo'] = logo
    SP['logo_glow'] = None
    SP['ring'] = ring_sprite()
    SP['blob_gold'] = soft_blob(1100, (205, 150, 30), .55, 3.0)
    SP['blob_cream'] = soft_blob(1300, (222, 178, 70), .30, 2.6)
    SP['dot_d'] = dot_sprite((240, 205, 100))
    SP['dot_c'] = dot_sprite((200, 150, 40))

    # fonds
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    t = (xx / W * .55 + yy / H * .45)
    dark = np.zeros((H, W, 3), np.float32)
    for c, (a, b) in enumerate(((14, 30), (13, 25), (11, 16))):
        dark[..., c] = a + (b - a) * t
    SP['bg_dark'] = dark
    cr = np.zeros((H, W, 3), np.float32)
    for c, (a, b) in enumerate(((252, 240), (248, 228), (238, 200))):
        cr[..., c] = a + (b - a) * t ** 1.3
    SP['bg_cream'] = cr

    # textes
    gt = GOLD_T
    M = lambda s: F('Medium', s)
    B = lambda s: F('Bold', s)
    SP['A'] = text_block([[("Bien plus qu'une", M(58), INK)], [('résidence', B(112), gt)]])
    SP['B'] = text_block([[("le début d'un", M(58), INK)], [('séjour', B(100), gt)], [("d'exception.", B(100), gt)]], lead=6)
    SP['C_head'] = text_block([[('Une autonomie ', M(58), INK), ('absolue', B(78), gt)],
                              [('24 heures sur 24', M(46), (110, 98, 78))]], align='center', lead=10)
    SP['D1'] = text_block([[('Une conciergerie', M(58), INK)], [('dédiée', B(116), gt)]])
    SP['D2'] = text_block([[('et une navette', M(58), INK)], [('aéroport', B(116), gt)]])
    SP['E'] = text_block([[('Une facturation', M(58), INK)], [('officielle', B(116), gt)], [('aux normes.', M(58), INK)]], lead=6)
    SP['F1'] = text_block([[('Le parfait équilibre entre', M(52), INK)],
                           [('élégance, intimité', B(104), gt)],
                           [('et totale sérénité.', M(52), INK)]], align='center', lead=8)
    SP['F2'] = text_block([[('Alors pourquoi', M(66), INK)], [('attendre ?', B(150), gt)],
                           [('Réservez dès maintenant votre séjour.', M(40), (110, 98, 78))]], align='center', lead=10)
    SP['tag1'], _ = rich_line([('Résidences meublées & immobilier de standing', F('Light', 40), (228, 216, 188))], 30)
    SP['tag2'], _ = rich_line([('à Ouagadougou', F('Bold', 44), GOLD_L)], 30)
    SP['out1'], _ = rich_line([('Le confort de chez soi,', F('Light', 50), (232, 222, 196))], 30)
    SP['out2'], _ = rich_line([("l'expérience en plus.", F('Bold', 66), GOLD_L)], 30)

    # bouton outro
    bw_, bh_ = 560, 100
    bm = rr_mask(bw_, bh_, 50)
    btn = sprite_from_mask(bm, lin_grad(bw_, bh_, GOLD_L, 0))
    bt, _ = rich_line([('Réservez dès maintenant', F('Bold', 36), INK)], 6)
    paste(btn, bt, (bw_ - bt.shape[1] - 50) // 2, (bh_ - bt.shape[0]) // 2 + 2)
    btn = with_shadow(btn, pad=60, blur=22, dy=14, op=.45, col=(200, 150, 20))
    SP['btn'] = btn

    # cartes
    SP['card_res'] = card_residence(420, 560, 'dark')
    SP['card_res_gold'] = card_residence(380, 520, 'gold')
    SP['card_res_small'] = card_residence(380, 520, 'dark')
    SP['card_air'] = card_airport()
    feats = [('bolt', 'Groupe électrogène', 'automatique'), ('drop', "Réserve d'eau privée", 'avec surpresseur'),
             ('snow', 'Climatisation', 'tropicalisée'), ('wifi', 'Fibre optique', 'haut débit')]
    SP['feat'] = [card_feature(i + 1, ic, a, b) for i, (ic, a, b) in enumerate(feats)]
    SP['chip'] = {k: chip(k) for k in ["Missions d'affaires", "Séjours d'exception", 'Navette aéroport', "15 min de l'aéroport"]}
    SP['phone'] = phone_sprite(logo)
    SP['invoice'] = invoice_card(logo)
    SP['stamp'] = stamp_sprite()
    SP['msgs'] = [('me', "Bonjour, j'arrive demain à 14h.", 14.7),
                  ('them', 'Bienvenue chez Saphil House !', 15.7),
                  ('them', "Votre navette vous attendra à l'aéroport.", 16.8),
                  ('me', 'Parfait, merci !', 18.0),
                  ('them', 'Excellent séjour à vous.', 18.6)]
    SP['bubbles'] = [bubble(m[1], m[0]) for m in SP['msgs']]

    rnd = random.Random(7)
    SP['parts'] = [(rnd.uniform(0, W), rnd.uniform(0, H + 100), rnd.uniform(18, 46), rnd.uniform(0, 6.28),
                    rnd.uniform(.45, 1.0), rnd.uniform(.5, 1.4)) for _ in range(46)]
    print("Assets built successfully!")


def particles(cv, t, kind):
    sp = SP['dot_d'] if kind == 'dark' else SP['dot_c']
    k = .85 if kind == 'dark' else .55
    for (x0, y0, v, ph, a0, sc) in SP['parts']:
        y = (y0 - v * t) % (H + 120) - 60
        x = x0 + 28 * math.sin(t * .6 + ph)
        tw = .6 + .4 * math.sin(t * 1.7 + ph * 3)
        blit(cv, sp, x, y, sc, a0 * tw * k)


# ---------------------------------------------------------------- scènes
def dark_scene(t, mode):
    cv = SP['bg_dark'].copy()
    br = 1 + .04 * math.sin(t * 1.3)
    blit(cv, SP['blob_gold'], 960, 400, 1.15 * br, .55 + .05 * math.sin(t * 1.3))
    particles(cv, t + (0 if mode == 'intro' else 11), 'dark')
    # anneaux (ambiant)
    for k in range(2):
        u = ((t - 1.0 - k * 1.3) % 2.6) / 2.6
        if t > 1.0 + k * 1.3 and u < 1:
            e = E_STD(u)
            blit(cv, SP['ring'], 960, 400, (210 + 230 * e) / 300, .33 * (1 - e))
    if mode == 'intro':
        put(cv, SP['logo'], 960, 400, t, .2, 99, din=1.1, dy=30, blur=14, s0=.86, dout=.1)
        put(cv, SP['tag1'], 960, 720, t, 1.3, 99, din=.8, dy=26, blur=12, dout=.1)
        put(cv, SP['tag2'], 960, 790, t, 1.55, 99, din=.8, dy=26, blur=12, dout=.1)
    else:
        put(cv, SP['logo'], 960, 380, t, .25, 99, din=1.1, dy=30, blur=14, s0=.86, dout=.1)
        put(cv, SP['out1'], 960, 700, t, 1.2, 99, din=.8, dy=26, blur=12, dout=.1)
        put(cv, SP['out2'], 960, 772, t, 1.45, 99, din=.8, dy=26, blur=12, dout=.1)
        put(cv, SP['btn'], 960, 905, t, 2.1, 99, din=.8, dy=26, blur=10, dout=.1)
    return cv


def mid_scene(t):
    cv = SP['bg_cream'].copy()
    blit(cv, SP['blob_cream'], 1500 + 40 * math.sin(t * .4), 220 + 30 * math.cos(t * .35), 1.0, .9)
    blit(cv, SP['blob_cream'], 300 + 50 * math.cos(t * .3), 950 + 25 * math.sin(t * .5), .8, .7)
    particles(cv, t, 'cream')

    LX = 200  # bord gauche des blocs de texte
    def left(sp):
        return LX - 44 + sp.shape[1] / 2

    # ---- S2
    put(cv, SP['A'], left(SP['A']), 520, t, 4.3, 6.3, dx=0, dy=34)
    put(cv, SP['B'], left(SP['B']), 520, t, 6.45, 8.45)
    if 4.5 < t < 9.1:
        cx = tween(t, 6.3, 7.2, 1450, 1520)
        cy = tween(t, 6.3, 7.2, 520, 450)
        rot = tween(t, 6.3, 7.2, -4, 4)
        put(cv, SP['card_res'], cx, cy, t, 4.5, 8.55, din=1.0, dy=60, dx=70, blur=12, rot=rot, amp=6, per=4.5)
    put(cv, SP['card_air'], 1190, 790, t, 6.7, 8.55, din=.9, dy=50, dx=-40, blur=12, rot=-3, amp=5, per=4.0, ph=1.2)

    # ---- S3 : autonomie
    put(cv, SP['C_head'], 960, 200, t, 8.9, 13.0, dy=30)
    xs = [354, 758, 1162, 1566]
    for k, sp in enumerate(SP['feat']):
        tin = 9.1 + .11 * k
        hl = bump(t, 10.7 + .55 * k, .6)
        put(cv, sp, xs[k], 650 - 14 * hl, t, tin, 13.0 + .05 * k, din=1.0, dx=620, dy=0, blur=12, s0=.98,
            mul=1 + .05 * hl, amp=0)

    # ---- S4 : conciergerie / navette (téléphone)
    put(cv, SP['D1'], left(SP['D1']), 440, t, 13.7, 16.2)
    put(cv, SP['D2'], left(SP['D2']), 440, t, 16.35, 19.4)
    c = SP['chip']
    put(cv, c["Missions d'affaires"], LX - 40 + c["Missions d'affaires"].shape[1] / 2, 700, t, 14.8, 16.2, dy=24)
    put(cv, c["Séjours d'exception"], LX - 40 + c["Séjours d'exception"].shape[1] / 2, 790, t, 15.05, 16.2, dy=24)
    put(cv, c['Navette aéroport'], LX - 40 + c['Navette aéroport'].shape[1] / 2, 700, t, 17.2, 19.4, dy=24)
    put(cv, c["15 min de l'aéroport"], LX - 40 + c["15 min de l'aéroport"].shape[1] / 2, 790, t, 17.45, 19.4, dy=24)
    PX, PY = 1430, 540
    put(cv, SP['phone'], PX, PY, t, 13.8, 19.5, din=1.0, dx=60, dy=70, blur=12, s0=.95, amp=7, per=4.2)
    if 14.5 < t < 19.5:
        fl = 7 * math.sin(2 * math.pi * t / 4.2)
        po = E_OUT((t - 19.5) / .45) if t > 19.5 else 0
        top = PY - 410 + fl
        cur = 172
        for (side, txt, tin), sp in zip(SP['msgs'], SP['bubbles']):
            bw_, bh_ = sp.shape[1] - 60, sp.shape[0] - 60
            if side == 'me':
                bx = PX - 200 + (400 - 14 - 26) - bw_ / 2
            else:
                bx = PX - 200 + 14 + 26 + bw_ / 2
            by = top + cur + bh_ / 2
            cur += bh_ + 18
            put(cv, sp, bx, by, t, tin, 19.5, din=.5, dout=.4, dy=22, blur=6, s0=.94)

    # ---- S5 : facturation
    put(cv, SP['E'], left(SP['E']), 520, t, 19.85, 23.85)
    put(cv, SP['invoice'], 1420, 545, t, 20.0, 23.95, din=1.0, dx=60, dy=60, blur=12, rot=3, amp=6, per=4.4)
    if 21.4 < t < 24.4:
        u = E_IN((t - 21.4) / .45)
        po = E_OUT((t - 23.95) / .4) if t > 23.95 else 0
        blit(cv, SP['stamp'], 1610, 700, 1 + .45 * (1 - u), u * (1 - po), 3 * (1 - u), -14 + 10 * (1 - u))

    # ---- S6 : équilibre + CTA
    put(cv, SP['F1'], 960, 520, t, 24.25, 26.3)
    put(cv, SP['F2'], 960, 520, t, 26.45, 28.45)
    put(cv, SP['card_res_small'], 270, 610, t, 24.45, 28.45, din=1.0, dx=-60, dy=50, blur=12, rot=-6, mul=.85, amp=6, per=4.6)
    put(cv, SP['card_res_gold'], 1650, 520, t, 24.6, 28.45, din=1.0, dx=60, dy=50, blur=12, rot=6, mul=.9, amp=6, per=4.0, ph=2)
    return cv


def circle_mix(a, b, cx, cy, r, feather=8):
    m = np.zeros((H, W), np.float32)
    if r > 1:
        cv2.circle(m, (int(cx), int(cy)), int(r), 1.0, -1, cv2.LINE_AA)
        m = cv2.GaussianBlur(m, (0, 0), feather)
    return a * (1 - m[..., None]) + b * m[..., None]


def render(t):
    T_I0, T_I1 = 3.75, 4.65     # intro -> crème
    T_O0, T_O1 = 28.0, 28.95    # crème -> outro
    if t < T_I0:
        cv = dark_scene(t, 'intro')
    elif t < T_I1:
        r = tween(t, T_I0, T_I1, 0, 1500)
        cv = circle_mix(dark_scene(t, 'intro'), mid_scene(t), 960, 400, r)
    elif t < T_O0:
        cv = mid_scene(t)
    elif t < T_O1:
        r = tween(t, T_O0, T_O1, 0, 1500)
        cv = circle_mix(mid_scene(t), dark_scene(t - T_O0, 'outro'), 960, 380, r)
    else:
        cv = dark_scene(t - T_O0, 'outro')
    if t > 32.6:
        cv = cv * max(0.0, 1 - (t - 32.6) / .8)
    return np.clip(cv, 0, 255).astype(np.uint8)


if __name__ == '__main__':
    build()
    mode = sys.argv[1] if len(sys.argv) > 1 else 'render'
    if mode == 'test':
        im = render(5.0)
        print("Render test frame 5.0 successful! Shape:", im.shape)
    elif mode == 'render':
        out = sys.argv[2] if len(sys.argv) > 2 else "assets/presentation.mp4"
        audio = sys.argv[3] if len(sys.argv) > 3 else "assets/saphil_motion_voice.mp3"
        n = int(DUR * FPS)
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [ffmpeg_bin, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '%dx%d' % (W, H),
               '-r', str(FPS), '-i', '-']
        if audio and os.path.exists(audio):
            cmd += ['-i', audio]
        cmd += ['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '18', '-pix_fmt', 'yuv420p']
        if audio and os.path.exists(audio):
            cmd += ['-c:a', 'aac', '-b:a', '192k', '-shortest']
        cmd += [out]
        
        print("Starting motion graphics video generation with ffmpeg...")
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        import time
        t0 = time.time()
        for i in range(n):
            im = render(i / FPS)
            p.stdin.write(cv2.cvtColor(im, cv2.COLOR_RGB2BGR).tobytes())
            if i % 60 == 0:
                print('Frame %d / %d (%.1f%%) - Elapsed: %.0fs' % (i, n, (i/n)*100, time.time() - t0), flush=True)
        p.stdin.close()
        p.wait()
        print('DONE! Video generated successfully at:', out)
