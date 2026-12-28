#!/usr/bin/env python3
"""MiMesia · Anteprime di condivisione.

Per ogni parte del sito che si può condividere (parole del dizionario, articoli, stanze e pagine)
crea una piccola pagina p/<nome>.html con i tag Open Graph (titolo, descrizione, immagine) e
un'immagine 1200x630 in img/condividi/. Chi apre il link viene portato subito al punto giusto del sito.

Gira da solo su GitHub (vedi .github/workflows/pubblica.yml) ogni volta che il sito cambia.
Prova in locale:  python3 strumenti/anteprime.py [--anche-bozze]
"""
import html, json, math, os, re, sys, unicodedata
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
FONT = os.path.join(ROOT, 'strumenti', 'font')
W, H = 1200, 630
BOZZE = '--anche-bozze' in sys.argv


def load(name):
    try:
        with open(os.path.join(ROOT, 'data', name + '.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def slug(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r'[^a-z0-9]+', '-', t).strip('-')[:70]
    return t or 'x'


def plain(md, n=180):
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', str(md or ''))
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'[#>*_`~-]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    if len(t) > n:
        t = t[:n].rsplit(' ', 1)[0].rstrip(',;:.') + '…'
    return t


def visible(x):
    return isinstance(x, dict) and (BOZZE or not x.get('bozza'))


# ---------- indirizzo del sito ----------
SITO = load('sito')
BASE = (os.environ.get('SITO_URL') or SITO.get('indirizzo_sito') or '').strip()
if not BASE:
    repo = os.environ.get('GITHUB_REPOSITORY', 'ewfevola/mimesia2')
    owner, name = repo.split('/', 1)
    BASE = f'https://{owner}.github.io/' if name.lower() == f'{owner.lower()}.github.io' else f'https://{owner}.github.io/{name}/'
if not BASE.endswith('/'):
    BASE += '/'

# ---------- caratteri ----------
def font(kind, size, weight=400, opsz=None):
    path = {'serif': 'Fraunces.ttf', 'serif-i': 'Fraunces-Italic.ttf', 'sans': 'Figtree.ttf'}[kind]
    f = ImageFont.truetype(os.path.join(FONT, path), size)
    try:
        if kind.startswith('serif'):
            f.set_variation_by_axes([opsz or min(144, size), weight, 50, 0])
        else:
            f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def wrap(draw, text, fnt, maxw, maxlines):
    words, lines, cur = str(text).split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=fnt) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > maxlines:
        lines = lines[:maxlines]
        while lines[-1] and draw.textlength(lines[-1] + '…', font=fnt) > maxw:
            lines[-1] = lines[-1].rsplit(' ', 1)[0]
        lines[-1] = lines[-1].rstrip(',;:.') + '…'
    return lines


# ---------- immagini ----------
PALETTE = {
    'parola':  ('#3b2a5e', '#7a4f86', '#e49a74'),
    'sezione': ('#241a36', '#4c3566', '#d9906e'),
    'notte':   ('#0f0d1f', '#2a2050', '#8f5f9e'),
    'lettera': ('#4a2c4f', '#9a5a6e', '#f0b48a'),
    'r0':      ('#4b3470', '#8e6bb8', '#c79bd6'),
    'r1':      ('#7d3f5f', '#c9786a', '#f0b48a'),
    'r2':      ('#2f3266', '#5a6bb0', '#9fb0e6'),
}
# tre toni, come il sito: mattino (lilla aranciato), giorno (lilla chiaro), sera (scuro)
TONI = {
    'giorno': {
        'parola':  ('#e8def8', '#cfbcee', '#efc4b4'),
        'sezione': ('#e9e0f8', '#cdbcec', '#e2c3e3'),
        'notte':   ('#e9e0f8', '#cdbcec', '#f3d6c6'),
        'lettera': ('#f3e8f6', '#e3cfe9', '#f2c6ae'),
        'r0':      ('#eee5fa', '#d6c5f1', '#c9b2ea'),
        'r1':      ('#f8e7e6', '#efcfcf', '#f0c0a8'),
        'r2':      ('#e7eafa', '#d0d6f2', '#bcc6ec'),
    },
    'mattino': {
        'parola':  ('#f0d9e8', '#e1bbd6', '#eeaa8c'),
        'sezione': ('#f3dde3', '#e4bfd5', '#eeac8e'),
        'notte':   ('#efdcec', '#dcbfdf', '#f3c2a6'),
        'lettera': ('#f7e2e2', '#ecc8cf', '#f1b292'),
        'r0':      ('#efe0f5', '#dcc4ec', '#e8b9c8'),
        'r1':      ('#f9e1da', '#f1c6b8', '#efae90'),
        'r2':      ('#e8e3f5', '#d3cbec', '#e6bfc4'),
    },
}
TONE = None  # tono in uso durante la generazione
LIGHT = lambda: TONE in TONI
def pal_of(name):
    return (TONI[TONE] if LIGHT() else PALETTE)[name]
INK = (46, 35, 56)


def hexrgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gradient(pal):
    a, b, glow = (hexrgb(c) for c in pal)
    sw, sh = 240, 126
    small = Image.new('RGB', (sw, sh))
    px = small.load()
    for y in range(sh):
        for x in range(sw):
            t = min(1, max(0, (x / sw) * 0.45 + (y / sh) * 0.75))
            px[x, y] = tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))
    img = small.resize((W, H), Image.BICUBIC)
    g = Image.new('L', (W, H), 0)
    ImageDraw.Draw(g).ellipse((W * 0.55, H * 0.45, W * 1.25, H * 1.45), fill=150)
    g = g.filter(ImageFilter.GaussianBlur(120))
    img = Image.composite(Image.new('RGB', (W, H), glow), img, g)
    s = Image.new('L', (W, H), 0)
    ImageDraw.Draw(s).ellipse((-W * 0.2, -H * 0.6, W * 0.55, H * 0.45), fill=70)
    s = s.filter(ImageFilter.GaussianBlur(110))
    return Image.composite(Image.new('RGB', (W, H), (255, 255, 255)), img, s)


def photo_bg(path):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im).convert('RGB')
    im = ImageOps.fit(im, (W, H), Image.LANCZOS)
    shade = Image.new('L', (W, H))
    d = ImageDraw.Draw(shade)
    for x in range(W):
        d.line([(x, 0), (x, H)], fill=int(110 + 125 * max(0, 1 - x / (W * 0.9))))
    if LIGHT():
        veil = (246, 240, 252) if TONE == 'giorno' else (250, 237, 234)
        shade = Image.new('L', (W, H))
        d = ImageDraw.Draw(shade)
        for x in range(W):
            d.line([(x, 0), (x, H)], fill=int(120 + 120 * max(0, 1 - x / (W * 0.9))))
        return Image.composite(Image.new('RGB', (W, H), veil), im, shade)
    return Image.composite(Image.new('RGB', (W, H), (26, 20, 36)), im, shade)


LOGO = None
def logo():
    global LOGO
    if LOGO is None:
        p = os.path.join(ROOT, 'img', 'logo-brain.png')
        if os.path.exists(p):
            l = Image.open(p).convert('RGBA')
            l.thumbnail((54, 54), Image.LANCZOS)
            LOGO = l
        else:
            LOGO = False
    return LOGO


def card(out, label, title, sub='', pal='sezione', italic=False, photo=None):
    if TONE:
        out = out.replace('.jpg', '-' + TONE + '.jpg')
    img = photo_bg(photo) if photo else gradient(pal_of(pal))
    d = ImageDraw.Draw(img)
    if pal == 'lettera':  # una busta, a destra
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        o = ImageDraw.Draw(ov)
        bx, by, bw, bh = 850, 250, 270, 180
        o.rounded_rectangle((bx, by, bx + bw, by + bh), 18, fill=(255, 246, 236, 235))
        o.polygon([(bx, by + 8), (bx + bw / 2, by + bh * 0.58), (bx + bw, by + 8)], fill=(246, 222, 206, 255))
        o.line([(bx + 6, by + 10), (bx + bw / 2, by + bh * 0.58), (bx + bw - 6, by + 10)], fill=(222, 180, 160, 255), width=3)
        o.ellipse((bx + bw / 2 - 24, by + bh * 0.58 - 24, bx + bw / 2 + 24, by + bh * 0.58 + 24), fill=(214, 108, 86, 255))
        ov = ov.rotate(-6, resample=Image.BICUBIC, center=(bx + bw / 2, by + bh / 2))
        img.paste(ov, (0, 0), ov)
        d = ImageDraw.Draw(img)
    if pal == 'notte':  # cielo stellato
        import random
        rnd = random.Random(7)
        for _ in range(260):
            x, y, r = rnd.random() * W, rnd.random() * H, rnd.choice((0.8, 1, 1.2, 1.6, 2.2))
            a = rnd.randint(120, 255)
            d.ellipse((x - r, y - r, x + r, y + r), fill=((150, 120, 200) if LIGHT() else (255, 255, 255) if a > 200 else (a, a, min(255, a + 20))))
        glow = Image.new('L', (W, H), 0)
        ImageDraw.Draw(glow).ellipse((W * 0.76, H * 0.12, W * 0.9, H * 0.4), fill=200)
        glow = glow.filter(ImageFilter.GaussianBlur(34))
        img = Image.composite(Image.new('RGB', (W, H), (255, 214, 170)), img, glow)
        d = ImageDraw.Draw(img)
        d.ellipse((W * 0.822, H * 0.245, W * 0.838, H * 0.275), fill=(255, 246, 232))
    x0, maxw = 80, (700 if photo else 740 if pal == 'lettera' else 820 if pal == 'notte' else 1040)
    # intestazione
    lg = logo()
    if lg:
        disc = Image.new('RGBA', (70, 70), (0, 0, 0, 0))
        ImageDraw.Draw(disc).ellipse((0, 0, 69, 69), fill=(255, 255, 255, 235))
        disc.alpha_composite(lg, ((70 - lg.width) // 2, (70 - lg.height) // 2))
        img.paste(disc, (x0, 64), disc)
    d.text((x0 + 88, 76), 'Studio MiMesia', font=font('serif', 34, 500, 36), fill=INK if LIGHT() else (255, 255, 255))
    d.text((x0 + 90, 114), 'Psicologia e Psicoterapia · Cinisi', font=font('sans', 20, 500), fill=(106, 93, 117) if LIGHT() else (255, 236, 222))
    # misura del titolo: la più grande che ci sta
    tf, lines = None, []
    for size in (118, 104, 96):   # su una riga sola, se ci sta
        tf = font('serif-i' if italic else 'serif', size, 400)
        if d.textlength(title, font=tf) <= maxw:
            lines = [title]
            break
    for size in (() if lines else (118, 104, 92, 80, 70, 60, 52)):
        tf = font('serif-i' if italic else 'serif', size, 400)
        lines = wrap(d, title, tf, maxw, 2 if size > 80 else 3)
        if not lines[-1].endswith('…') or size == 52:
            break
    lh = int(tf.size * 1.08)
    sf = font('sans', 30, 400)
    subl = wrap(d, sub, sf, maxw, 3) if sub else []
    block = (44 if label else 0) + lh * len(lines) + ((14 + 42 * len(subl)) if subl else 0)
    top, bottom = 180, H - 56
    cut = False
    while subl and block > bottom - top:
        subl = subl[:-1]
        block -= 42
        cut = True
    if cut and subl:
        subl[-1] = subl[-1].rstrip(',;:.') + '…'
    y = max(top, top + (bottom - top - block) // 2)
    if label:
        d.text((x0, y), label.upper(), font=font('sans', 22, 700), fill=(176, 86, 46) if LIGHT() else (255, 214, 180))
        y += 44
    for ln in lines:
        d.text((x0 - 4, y), ln, font=tf, fill=INK if LIGHT() else (255, 255, 255))
        y += lh
    if subl:
        y += 14
        for ln in subl:
            d.text((x0, y), ln, font=sf, fill=(70, 58, 87) if LIGHT() else (255, 244, 236))
            y += 42
    img.save(out, 'JPEG', quality=86, optimize=True, progressive=True)


def fit_photo(src, out):
    if TONE:
        out = out.replace('.jpg', '-' + TONE + '.jpg')
    im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    ImageOps.fit(im, (W, H), Image.LANCZOS).save(out, 'JPEG', quality=86, optimize=True, progressive=True)


# ---------- pagine ----------
E = lambda s: html.escape(str(s or ''), quote=True)


def page(name, title, desc, image, target, kind='website'):
    if TONE:
        name = name + '-' + TONE
        image = image.replace('.jpg', '-' + TONE + '.jpg')
        target = target + ('&' if '?' in target else '?') + 'ora=' + TONE
    url = BASE + 'p/' + name + '.html'
    img = BASE + image
    bg, fg = {'mattino': ('#f6e4e1', '#2e2338'), 'giorno': ('#ece4f8', '#2e2338')}.get(TONE, ('#131126', '#efe9f3'))
    doc = f'''<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{E(url)}">
<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="Studio MiMesia">
<meta property="og:locale" content="it_IT">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(url)}">
<meta property="og:image" content="{E(img)}">
<meta property="og:image:secure_url" content="{E(img)}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{E(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{E(title)}">
<meta name="twitter:description" content="{E(desc)}">
<meta name="twitter:image" content="{E(img)}">
<meta name="theme-color" content="#1a1424">
<meta name="robots" content="noindex, follow">
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:{bg};color:{fg};font:17px/1.5 system-ui,sans-serif;text-align:center;padding:24px}}a{{color:#c4643a}}p{{opacity:0;animation:vedi .3s 1.5s forwards}}@keyframes vedi{{to{{opacity:1}}}}</style>
</head>
<body>
<p>Ti porto su <a href="{E(target)}">{E(title)}</a>…</p>
<script>location.replace({json.dumps(target)})</script>
</body>
</html>
'''
    with open(os.path.join(ROOT, 'p', name + '.html'), 'w', encoding='utf-8') as f:
        f.write(doc)


def build():
    os.makedirs(os.path.join(ROOT, 'p'), exist_ok=True)
    os.makedirs(os.path.join(ROOT, 'img', 'condividi'), exist_ok=True)
    A = load('approfondimenti')
    made = []

    def img_of(path):
        p = os.path.join(ROOT, str(path or '').lstrip('/'))
        return p if path and os.path.isfile(p) else None

    # stanze
    rooms = []
    for i, r in enumerate(A.get('stanze') or []):
        if not isinstance(r, dict):
            continue
        rid = slug(r.get('id') or r.get('nome'))
        rooms.append((rid, r, i))
        name = 'stanza-' + rid
        card(os.path.join(ROOT, 'img/condividi', name + '.jpg'), 'Approfondimenti · una stanza', r.get('nome', ''),
             r.get('descrizione', ''), pal='r%d' % (i % 3), photo=img_of(r.get('immagine')))
        page(name, (r.get('nome') or 'Stanza') + ' · Studio MiMesia', plain(r.get('descrizione'), 200),
             'img/condividi/' + name + '.jpg', '../?stanza=' + rid)
        made.append(name)

    def room_of(code):
        s = slug(code)
        for rid, r, i in rooms:
            if rid == s or slug(r.get('nome')) == s or (s and s in slug(r.get('nome'))):
                return rid, r, i
        return None

    # articoli
    for a in A.get('articoli') or []:
        if not visible(a) or not a.get('titolo'):
            continue
        s = slug(a['titolo'])
        name = 'articolo-' + s
        rm = room_of(a.get('stanza'))
        out = os.path.join(ROOT, 'img/condividi', name + '.jpg')
        ph = img_of(a.get('immagine'))
        if ph:
            fit_photo(ph, out)
        else:
            card(out, (rm[1].get('nome') if rm else 'Approfondimenti'), a['titolo'], a.get('sommario') or a.get('autore') or '',
                 pal='r%d' % (rm[2] % 3) if rm else 'sezione')
        desc = a.get('sommario') or plain(a.get('testo'), 190)
        by = ' · ' + a['autore'] if a.get('autore') else ''
        page(name, a['titolo'] + by, desc, 'img/condividi/' + name + '.jpg', '../?leggi=' + s, 'article')
        made.append(name)

    # parole del dizionario
    DIC = A.get('dizionario') or {}
    for w in DIC.get('parole') or []:
        if not visible(w) or not w.get('parola'):
            continue
        s = slug(w['parola'])
        name = 'parola-' + s
        card(os.path.join(ROOT, 'img/condividi', name + '.jpg'), DIC.get('titolo') or 'Il dizionario delle cose che sentiamo',
             w['parola'], w.get('breve') or plain(w.get('testo'), 110), pal='parola', italic=True)
        page(name, w['parola'] + ' · ' + (DIC.get('titolo') or 'Il dizionario delle cose che sentiamo'),
             w.get('breve') or plain(w.get('testo'), 190), 'img/condividi/' + name + '.jpg', '../?parola=' + s, 'article')
        made.append(name)

    # pagine del sito
    P = A.get('pagina') or {}
    LET = A.get('letture') or {}
    DQ = A.get('domande') or {}
    lab, pra, dia, chi, stu, con = (load(n) for n in ('laboratori', 'pratiche', 'diario', 'chisono', 'studio', 'contatti'))
    dia_p = dia.get('pagina') or {}
    foto_chi = chi.get('foto') if isinstance(chi.get('foto'), str) else None
    foto_stu = None
    for f in stu.get('foto') or []:
        if isinstance(f, dict) and img_of(f.get('immagine')):
            foto_stu = f.get('immagine')
            break
    HOME = load('home')
    SEZ = [
        ('home', (HOME.get('studio') or 'Studio di Psicologia e Psicoterapia').replace('\n', ' '),
         ((HOME.get('titolo') or 'Prima di tutto,') + ' ' + (HOME.get('titolo_corsivo') or 'respira.')).replace('\n', ' '),
         HOME.get('testo') or 'Ogni incontro, qui, comincia dal respiro.', None),
        ('approfondimenti', 'Approfondimenti', P.get('titolo') or 'Le stanze', P.get('testo'), None),
        ('dizionario', 'Una parola alla settimana', DIC.get('titolo') or 'Il dizionario delle cose che sentiamo', DIC.get('testo'), None),
        ('domande', DQ.get('etichetta') or 'senza nome, senza giudizio', DQ.get('titolo') or 'Le domande che non osi fare',
         DQ.get('testo') or 'Scrivi una domanda in forma anonima e leggi le risposte della Dott.ssa Caterina Vitale.', None),
        ('letture', 'Da tenere sul comodino', LET.get('titolo') or 'Letture consigliate', LET.get('testo'), None),
        ('laboratori', lab.get('etichetta') or 'il cuore di MiMesia', lab.get('titolo') or 'I laboratori', lab.get('testo'), 'img/sala-gruppo.jpg'),
        ('pratiche', pra.get('etichetta') or 'cinque minuti per tornare a te', pra.get('titolo') or 'Pratiche guidate', pra.get('testo'), 'img/respiro.jpg'),
        ('diario', dia_p.get('etichetta') or 'pensieri lungo il cammino', dia_p.get('titolo') or 'Diario', dia_p.get('testo'), None),
        ('chi-sono', chi.get('etichetta') or 'benvenuta, benvenuto', chi.get('nome') or 'Dott.ssa Caterina Vitale', chi.get('ruolo') or 'Psicologa e Psicoterapeuta', foto_chi),
        ('studio', stu.get('galleria_etichetta') or 'da vedere, prima di venire', stu.get('galleria_titolo') or 'Galleria', stu.get('galleria_testo') or 'Lo studio, i laboratori, i momenti condivisi: uno sguardo dentro MiMesia.', foto_stu),
        ('contatti', con.get('etichetta') or 'quando vuoi', con.get('titolo') or 'Vieni a trovarci', con.get('indirizzo') or con.get('testo'), 'img/ingresso.jpg'),
    ]
    # Lascia andare un pensiero
    LA = load('home').get('lascia') or {}
    card(os.path.join(ROOT, 'img/condividi', 'lascia-andare.jpg'), LA.get('etichetta') or 'un minuto di leggerezza',
         LA.get('titolo') or 'Lascia andare un pensiero',
         'Scrivilo, poi guardalo allontanarsi tra le stelle.', pal='notte')
    page('lascia-andare', (LA.get('titolo') or 'Lascia andare un pensiero') + ' · Studio MiMesia',
         'Un minuto di leggerezza: scrivi ciò che ti pesa e guardalo allontanarsi tra le stelle mentre respiri. Nessuno lo leggerà: non viene salvato né inviato.',
         'img/condividi/lascia-andare.jpg', '../?lascia=1')
    made.append('lascia-andare')

    # Scrivi a te, per dopo
    LT = dia.get('lettera') or {}
    card(os.path.join(ROOT, 'img/condividi', 'lettera.jpg'), LT.get('etichetta') or 'una lettera nel tempo',
         LT.get('titolo') or 'Scrivi a te, per dopo',
         'Una lettera alla persona che sarai, nel giorno che scegli.', pal='lettera')
    page('lettera', (LT.get('titolo') or 'Scrivi a te, per dopo') + ' · Studio MiMesia',
         'Scrivi una lettera alla persona che sarai tra qualche mese e scegli quando riceverla: quel giorno il tuo calendario te la restituirà. Il sito non la legge e non la conserva.',
         'img/condividi/lettera.jpg', '../?vai=lettera&lettera=1')
    made.append('lettera')

    for sid, label, title, text, ph in SEZ:
        name = 'pagina-' + sid
        card(os.path.join(ROOT, 'img/condividi', name + '.jpg'), label, title, plain(text, 120), pal='sezione', photo=img_of(ph))
        page(name, title + ' · Studio MiMesia', plain(text, 200) or 'Studio MiMesia, psicologia e psicoterapia a Cinisi.',
             'img/condividi/' + name + '.jpg', '../' if sid == 'home' else '../?vai=' + sid)
        made.append(name)

    return made


def main():
    global TONE
    allm = []
    for t in (None, 'mattino', 'giorno', 'sera'):
        TONE = t
        allm += [m + ('-' + t if t else '') for m in build()]
    with open(os.path.join(ROOT, 'p', 'elenco.json'), 'w', encoding='utf-8') as f:
        json.dump(sorted(allm), f)
    print('Anteprime create:', len(allm), '·', BASE)


if __name__ == '__main__':
    main()
