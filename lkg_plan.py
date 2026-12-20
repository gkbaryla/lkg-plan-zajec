#!/usr/bin/env python3
"""LKG – plan zajęć na dziś: plakat + opis + (opcjonalnie) wysyłka na Telegram.

Użycie:
  python lkg_plan.py                  # dzisiejsza data (Europe/Warsaw), tylko generuje
  python lkg_plan.py --date 2026-12-06
  python lkg_plan.py --send           # generuje i wysyła (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_THREAD_ID)
"""
import argparse, datetime as dt, json, os, sys
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
A = ROOT / "assets"
F = ROOT / "fonts"
TZ = ZoneInfo("Europe/Warsaw")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DNI = ["PONIEDZIAŁEK", "WTOREK", "ŚRODA", "CZWARTEK", "PIĄTEK", "SOBOTA", "NIEDZIELA"]
MIES = ["STYCZNIA", "LUTEGO", "MARCA", "KWIETNIA", "MAJA", "CZERWCA", "LIPCA",
        "SIERPNIA", "WRZEŚNIA", "PAŹDZIERNIKA", "LISTOPADA", "GRUDNIA"]
YEL = np.array([20, 196, 255], np.float32)   # BGR
WHITE = np.array([255, 255, 255], np.float32)
BLACK = np.array([6, 4, 3], np.float32)


def font(name, var, size=200):
    f = ImageFont.truetype(str(F / name), size)
    if var:
        f.set_variation_by_name(var)
    return f


FB = lambda: font("Montserrat.ttf", "ExtraBold")
FI = lambda: font("Montserrat-Italic.ttf", "ExtraBold Italic")


def text_mask(t, f, cap_h, slant=0.0):
    """Render text -> float alpha mask; scaled so that capital height == cap_h px."""
    can = Image.new("L", (int(f.size * (len(t) + 2)), int(f.size * 1.8)), 0)
    d = ImageDraw.Draw(can)
    d.text((f.size // 2, f.size // 3), t, font=f, fill=255)
    a = np.asarray(can, np.float32) / 255
    # cap height reference from "H"
    ref = Image.new("L", (f.size * 2, int(f.size * 1.8)), 0)
    ImageDraw.Draw(ref).text((f.size // 2, f.size // 3), "H", font=f, fill=255)
    r = np.asarray(ref) > 100
    ry = np.where(r.any(1))[0]
    cap_top, cap_px = ry.min(), ry.max() - ry.min() + 1
    ys = np.where(a.max(1) > 0.1)[0]
    xs = np.where(a.max(0) > 0.1)[0]
    top = min(ys.min(), cap_top)
    a = a[top:ys.max() + 1, xs.min():xs.max() + 1]
    s = cap_h / cap_px
    a = cv2.resize(a, (max(1, round(a.shape[1] * s)), max(1, round(a.shape[0] * s))), interpolation=cv2.INTER_AREA)
    off = round((cap_top - top) * s)  # pixels above cap top (accents)
    return a, off


def blend(img, a, x, y, col, opacity=1.0):
    h, w = a.shape
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    aa = a[y0 - y:y1 - y, x0 - x:x1 - x][..., None] * opacity
    img[y0:y1, x0:x1, :3] = img[y0:y1, x0:x1, :3] * (1 - aa) + col * aa


def put_text(img, t, f, cap_h, x, y_cap, col, anchor="l", max_w=None, glow=None):
    a, off = text_mask(t, f, cap_h)
    if max_w and a.shape[1] > max_w:
        a = cv2.resize(a, (max_w, a.shape[0]), interpolation=cv2.INTER_AREA)
    w = a.shape[1]
    xx = x - w // 2 if anchor == "c" else (x - w if anchor == "r" else x)
    if glow is not None:
        g = cv2.GaussianBlur(a, (0, 0), 6)
        blend(img, g, xx, y_cap - off, glow, 0.35)
    blend(img, a, xx, y_cap - off, col)
    return w


# ---------------------------------------------------------------- card
CARD_W, CARD_H = 1110, 226


def make_card(sess, edu, time_str):
    card = cv2.imread(str(A / "card.png"), cv2.IMREAD_UNCHANGED).astype(np.float32)
    rgb, alpha = card[..., :3].copy(), card[..., 3] / 255
    H, W = alpha.shape
    poly = np.array([(48, 10), (W - 48, 10), (W - 18, 40), (W - 18, H - 40), (W - 48, H - 10),
                     (48, H - 10), (18, H - 40), (18, 40)], np.int32)
    inner = np.zeros((H, W), np.uint8)
    cv2.fillPoly(inner, [poly], 255)
    inner = cv2.erode(inner, np.ones((7, 7), np.uint8)).astype(np.float32) / 255
    # gold glow behind portrait
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((xx - 170) / 150.0) ** 2 + ((yy - 150) / 120.0) ** 2)) * 0.85
    glow *= inner
    rgb = rgb * (1 - glow[..., None]) + np.array([0, 150, 255], np.float32) * glow[..., None]
    # thumbnail (session poster) instead of portrait
    if sess.get("thumb") and (A / sess["thumb"]).exists():
        t = cv2.imread(str(A / sess["thumb"])).astype(np.float32)
        th = 178; tw = round(t.shape[1] * th / t.shape[0])
        t = cv2.resize(t, (tw, th), interpolation=cv2.INTER_AREA)
        ma = np.zeros((th, tw), np.uint8)
        cv2.rectangle(ma, (8, 0), (tw - 9, th - 1), 255, -1); cv2.rectangle(ma, (0, 8), (tw - 1, th - 9), 255, -1)
        for cx_, cy_ in ((8, 8), (tw - 9, 8), (8, th - 9), (tw - 9, th - 9)):
            cv2.circle(ma, (cx_, cy_), 8, 255, -1, cv2.LINE_AA)
        ta = ma.astype(np.float32)[..., None] / 255
        tx, ty = 175 - tw // 2, H // 2 - th // 2
        reg = rgb[ty:ty + th, tx:tx + tw]
        reg[:] = reg * (1 - ta) + t * ta
        ring = np.zeros((th + 6, tw + 6), np.uint8)
        cv2.rectangle(ring, (1, 1), (tw + 4, th + 4), 255, 2, cv2.LINE_AA)
        ra = ring.astype(np.float32)[..., None] / 255
        reg2 = rgb[ty - 3:ty + th + 3, tx - 3:tx + tw + 3]
        reg2[:] = reg2 * (1 - ra) + YEL * ra
        p = None
    else:
        p = cv2.imread(str(A / edu["photo"]), cv2.IMREAD_UNCHANGED).astype(np.float32)
    if p is not None:
      ph = 212
      s = ph / p.shape[0]
      p = cv2.resize(p, (round(p.shape[1] * s), ph), interpolation=cv2.INTER_AREA)
      pw = p.shape[1]
      if pw > 290:
          cx = pw // 2
          p = p[:, cx - 145:cx + 145].copy()
          pw = 290
          fade = np.clip(np.minimum(np.arange(pw), pw - 1 - np.arange(pw)) / 40.0, 0, 1)
          p[..., 3] *= fade[None, :]
      px, py = 175 - pw // 2, H - 10 - ph
      pa = p[..., 3] / 255 * inner[py:py + ph, px:px + pw]
      region = rgb[py:py + ph, px:px + pw]
      region[:] = region * (1 - pa[..., None]) + p[..., :3] * pa[..., None]
    # names
    fb = FB()
    nx = 405
    sub = edu.get("subtitle")
    y1, y2 = (62, 108) if sub else (74, 122)
    put_text(rgb, edu["first"], fb, 30, nx, y1, WHITE, "c", max_w=165)
    put_text(rgb, edu["last"], fb, 35, nx, y2, YEL, "c", max_w=165)
    if sub:
        put_text(rgb, sub, fb, 15, nx, 160, WHITE, "c", max_w=165)
    # time
    put_text(rgb, time_str, fb, 46, 597, 98, YEL, "c", max_w=170)
    put_text(rgb, "(PL)", fb, 22, 597, 160, WHITE, "c")
    # topic
    fi = FI()
    lines = sess["title"]
    n = len(lines)
    cap = {1: 40, 2: 38, 3: 30, 4: 26}[min(n, 4)]
    lh = cap * 1.38
    total = cap + lh * (n - 1)
    ytop = int(H / 2 - total / 2)
    for i, ln in enumerate(lines):
        put_text(rgb, ln, fi, cap, 728, int(ytop + i * lh), WHITE, max_w=232)
    # icon
    ic = cv2.imread(str(A / f"i_{sess['icon']}.png"), 0).astype(np.float32) / 255
    s = min(92 / ic.shape[0], 104 / ic.shape[1])
    ic = cv2.resize(ic, (round(ic.shape[1] * s), round(ic.shape[0] * s)), interpolation=cv2.INTER_AREA)
    blend(rgb, ic, 1022 - ic.shape[1] // 2, H // 2 - ic.shape[0] // 2, YEL)
    alpha = np.maximum(alpha, glow)
    return np.dstack([rgb, alpha * 255])


# ---------------------------------------------------------------- poster
def sessions_for(date, cfg):
    key = date.isoformat()
    if key in cfg.get("overrides", {}):
        items = cfg["overrides"][key]
    else:
        items = cfg["weekly"][DAYS[date.weekday()]]
    items = [list(x) for x in items]
    for ch in cfg.get("changes", []):
        if ch["date"] == key:
            items = [x for x in items if not (x[0] == ch["time"] and x[1] == ch["session"])]
        if ch.get("action") in ("move", "add") and ch.get("new_date") == key:
            items.append([ch["new_time"], ch["session"]])
    out = []
    for t, sid in sorted(items, key=lambda x: x[0]):
        s = cfg["sessions"][sid]
        out.append((t, sid, s, cfg["educators"][s["who"]]))
    return out


# ---------------------------------------------------------------- motyw sezonowy
def season_theme(date):
    """Motyw z schedule.json -> "theme": [{"from":"MM-DD","to":"MM-DD","bg":..,"bg3":..,"overlay":..}]"""
    try:
        cfg = json.loads((ROOT / "schedule.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    md = date.strftime("%m-%d")
    for t in cfg.get("theme", []):
        a, b = t["from"], t["to"]
        if (a <= md <= b) if a <= b else (md >= a or md <= b):
            return t
    return None


def theme_bg(date, n):
    t = season_theme(date)
    if t:
        f = t.get("bg3") if n >= 3 and t.get("bg3") else t.get("bg")
        if f and (A / f).exists():
            return f
    return "bg.png"


def theme_overlay(img, date):
    """Nakłada przezroczystą nakładkę sezonową (np. lampki + śnieg) na grafikę 1080x1080."""
    t = season_theme(date)
    if not t or not t.get("overlay") or not (A / t["overlay"]).exists():
        return img
    o = cv2.imread(str(A / t["overlay"]), cv2.IMREAD_UNCHANGED).astype(np.float32)
    H, W = img.shape[:2]
    if o.shape[:2] != (H, W):
        o = cv2.resize(o, (W, H), interpolation=cv2.INTER_AREA)
    a = o[..., 3:] / 255
    return img * (1 - a) + o[..., :3] * a


def make_poster(date, items, out_path, label=None):
    bg = cv2.imread(str(A / theme_bg(date, len(items)))).astype(np.float32)
    H, W = bg.shape[:2]
    # date in banner
    label = label or f"{DNI[date.weekday()]}, {date.day} {MIES[date.month - 1]} {date.year}"
    put_text(bg, label, FI(), 36, 503, 208, BLACK, "c", max_w=600)
    # cards
    n = len(items)
    top, bot = 282, 1010
    avail = bot - top
    gap = 26 if n <= 3 else 14
    sc = min(1.0, (avail - gap * (n - 1)) / (n * CARD_H))
    ch, cw = round(CARD_H * sc), round(CARD_W * sc)
    total = n * ch + (n - 1) * gap
    y = top + (avail - total) // 2
    for t, sid, s, e in items:
        c = make_card(s, e, t)
        c = cv2.resize(c, (cw, ch), interpolation=cv2.INTER_AREA)
        x = (W - cw) // 2
        a = c[..., 3:] / 255
        bg[y:y + ch, x:x + cw] = bg[y:y + ch, x:x + cw] * (1 - a) + c[..., :3] * a
        y += ch + gap
    cv2.imwrite(str(out_path), np.clip(bg, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
    return out_path


# ---------------------------------------------------------------- caption
NOLINK = "Link podamy wkrótce, przed spotkaniem"


def sess_link(s, e):
    """Link sesji: własny link sesji ma pierwszeństwo; pusty ("") = jeszcze nieznany."""
    return s["link"] if "link" in s else e["link"]


def make_caption(date, items):
    dzien = DNI[date.weekday()].capitalize()
    mies = MIES[date.month - 1].lower()
    L = ["🚀 LKG – PLAN ZAJĘĆ NA DZIŚ!", f"📅 {dzien}, {date.day} {mies} {date.year}",
         "🇵🇱 Godziny czasu polskiego", "━━━━━━━━━━━━━━━━"]
    for t, sid, s, e in items:
        L += ["", f"{s['emoji']} {t} – {s['caption_title']}", f"{e['role']} {e['full']}"]
        if e.get("translation"):
            L.append("🇵🇱 Tłumaczenie na polski")
        L.append(f"🔗 {sess_link(s, e) or NOLINK}")
    L += ["━━━━━━━━━━━━━━━━", "🔥 Wiedza jest dostępna. Teraz wszystko zależy od Ciebie!"]
    return "\n".join(L)


# ---------------------------------------------------------------- telegram
def tg_send(photo, caption):
    import requests
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        print("Brak TELEGRAM_BOT_TOKEN – pomijam wysyłkę (dodaj secret w GitHubie).")
        return
    chat = os.environ["TELEGRAM_CHAT_ID"]
    thread = os.environ.get("TELEGRAM_THREAD_ID")
    base = f"https://api.telegram.org/bot{tok}"
    data = {"chat_id": chat}
    if thread:
        data["message_thread_id"] = thread
    with open(photo, "rb") as fh:
        if len(caption) <= 1024:
            r = requests.post(f"{base}/sendPhoto", data={**data, "caption": caption}, files={"photo": fh}, timeout=60)
            r.raise_for_status()
            return
        r = requests.post(f"{base}/sendPhoto", data=data, files={"photo": fh}, timeout=60)
        r.raise_for_status()
    r = requests.post(f"{base}/sendMessage", data={**data, "text": caption, "disable_web_page_preview": True}, timeout=60)
    r.raise_for_status()


RED = np.array([60, 40, 255], np.float32)


def make_reminder_poster(date, item, kind, out_path):
    """Minimalistyczne przypomnienie 1080x1080."""
    W = H = 1080
    t, sid, sess, edu = item
    hot = RED if kind == "m5" else YEL
    yy, xx = np.mgrid[0:H, 0:W]
    img = np.zeros((H, W, 3), np.float32) + 6
    glow = np.exp(-(((xx - W / 2) / 520.0) ** 2 + ((yy - 560) / 420.0) ** 2)) * 0.10
    img = img * (1 - glow[..., None]) + hot * glow[..., None]
    fb, fi = FB(), FI()
    # logo
    lg = cv2.imread(str(A / "logo_lkg.png"), cv2.IMREAD_UNCHANGED).astype(np.float32)
    s = 46 / lg.shape[0]
    lg = cv2.resize(lg, (round(lg.shape[1] * s), 46), interpolation=cv2.INTER_AREA)
    a = lg[..., 3:] / 255
    img[60:106, 70:70 + lg.shape[1]] = img[60:106, 70:70 + lg.shape[1]] * (1 - a) + lg[..., :3] * a
    put_text(img, f"{t} (PL)", fb, 24, W - 70, 71, np.array([170, 170, 170], np.float32), "r")
    # countdown
    top_label = "SESJA STARTUJE" if kind == "h1" else "STARTUJEMY"
    w = put_text(img, top_label, fb, 24, W // 2, 190, np.array([170, 170, 170], np.float32), "c")
    if kind == "m5":
        dot = np.zeros((H, W), np.float32)
        cv2.circle(dot, (W // 2 - w // 2 - 24, 202), 9, 1.0, -1, cv2.LINE_AA)
        img = img * (1 - dot[..., None]) + RED * dot[..., None]
    big = "ZA 1 GODZINĘ" if kind == "h1" else "ZA 5 MINUT"
    put_text(img, big, fb, 96, W // 2, 248, WHITE if kind == "h1" else RED, "c", max_w=940)
    # portrait in circle
    R, cx, cy = 150, W // 2, 560
    disc = np.zeros((H, W), np.float32)
    cv2.circle(disc, (cx, cy), R, 1.0, -1, cv2.LINE_AA)
    dgrad = np.exp(-(((xx - cx) / 160.0) ** 2 + ((yy - cy - 60) / 160.0) ** 2))
    disccol = np.array([10, 60, 110], np.float32)[None, None] * dgrad[..., None] + 14
    img = img * (1 - disc[..., None]) + disccol * disc[..., None]
    p = cv2.imread(str(A / edu["photo"]), cv2.IMREAD_UNCHANGED).astype(np.float32)
    ph = int(R * 2.05)
    sc = ph / p.shape[0]
    p = cv2.resize(p, (round(p.shape[1] * sc), ph), interpolation=cv2.INTER_AREA)
    px, py = cx - p.shape[1] // 2, cy + R - ph + 6
    x0, x1 = max(0, px), min(W, px + p.shape[1])
    sub = p[:, x0 - px:x1 - px]
    pa = sub[..., 3] / 255 * disc[py:py + ph, x0:x1]
    reg = img[py:py + ph, x0:x1]
    reg[:] = reg * (1 - pa[..., None]) + sub[..., :3] * pa[..., None]
    ring = np.zeros((H, W), np.float32)
    cv2.circle(ring, (cx, cy), R + 6, 1.0, 3, cv2.LINE_AA)
    img = img * (1 - ring[..., None]) + hot * ring[..., None]
    # texts
    name = f"{edu['first']} {edu['last']}"
    put_text(img, name, fb, 40, W // 2, 760, WHITE, "c")
    put_text(img, sess["caption_title"], fi, 30, W // 2, 826, hot, "c", max_w=900)
    if edu.get("translation"):
        put_text(img, "TŁUMACZENIE NA JĘZYK POLSKI", fb, 18, W // 2, 884, np.array([150, 150, 150], np.float32), "c")
    line = np.zeros((H, W), np.float32)
    cv2.line(line, (W // 2 - 60, 950), (W // 2 + 60, 950), 1.0, 2, cv2.LINE_AA)
    img = img * (1 - line[..., None]) + hot * line[..., None]
    put_text(img, "LINK DO SESJI W OPISIE", fb, 20, W // 2, 980, np.array([170, 170, 170], np.float32), "c")
    img = theme_overlay(img, date)
    cv2.imwrite(str(out_path), np.clip(img, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
    return out_path


def make_reminder_caption(kind, item):
    t, sid, s, e = item
    head = "⏰ UWAGA! ZA GODZINĘ STARTUJE SESJA!" if kind == "h1" else "🔴 ZA 5 MINUT STARTUJEMY!"
    L = [head, "", f"{s['emoji']} {t} (PL) – {s['caption_title']}", f"{e['role']} {e['full']}"]
    if e.get("translation"):
        L.append("🇵🇱 Dostępne tłumaczenie na język polski!")
    if kind == "h1":
        L += ["", s["desc"], "", "🔗 Dołącz do zajęć LIVE:", sess_link(s, e) or NOLINK, "", "🔔 Bądź na czas – do zobaczenia!"]
    else:
        L += ["", "🔗 Wchodź teraz:", sess_link(s, e) or NOLINK, "", "🔥 Nie przegap – zaczynamy!"]
    return "\n".join(L)


def events_for(date, cfg):
    """Lista zdarzeń dnia: (kiedy, klucz, rodzaj, pozycje)."""
    items = sessions_for(date, cfg)
    if not items:
        return []
    ev = [(dt.datetime.combine(date, dt.time(6, 0), TZ), f"{date}_daily", "daily", items)]
    for it in items:
        h, m = map(int, it[0].split(":"))
        start = dt.datetime.combine(date, dt.time(h, m), TZ)
        ev.append((start - dt.timedelta(hours=1), f"{date}_{it[0].replace(':','')}_{it[1]}_h1", "h1", [it]))
        ev.append((start - dt.timedelta(minutes=5), f"{date}_{it[0].replace(':','')}_{it[1]}_m5", "m5", [it]))
    return sorted(ev, key=lambda e: e[0])


def change_poster(ch, cfg, out_path):
    s = cfg["sessions"][ch["session"]]; e = cfg["educators"][s["who"]]
    W = H = 1080
    moved = ch["action"] == "move"
    added = ch["action"] == "add"
    hot = YEL if (moved or added) else RED
    GREY = np.array([150, 150, 150], np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    img = np.zeros((H, W, 3), np.float32) + 6
    g = np.exp(-(((xx - W / 2) / 520.0) ** 2 + ((yy - 520) / 420.0) ** 2)) * 0.10
    img = img * (1 - g[..., None]) + hot * g[..., None]
    fb, fi = FB(), FI()
    lg = cv2.imread(str(A / "logo_lkg.png"), cv2.IMREAD_UNCHANGED).astype(np.float32)
    sc = 46 / lg.shape[0]; lg = cv2.resize(lg, (round(lg.shape[1] * sc), 46), interpolation=cv2.INTER_AREA)
    a = lg[..., 3:] / 255; img[60:106, 70:70 + lg.shape[1]] = img[60:106, 70:70 + lg.shape[1]] * (1 - a) + lg[..., :3] * a
    put_text(img, "ZMIANA W GRAFIKU", fb, 24, W - 70, 71, GREY, "r")
    put_text(img, "DODATKOWA SESJA" if ch["action"] == "add" else "SESJA", fb, 30, W // 2, 132 if ch["action"] == "add" else 160, GREY, "c")
    put_text(img, "PRZENIESIONA" if moved else ("NA ŻYWO" if added else "ODWOŁANA"), fb, 92, W // 2, 208, hot, "c", max_w=940)
    R, cx, cy = 120, W // 2, 470
    disc = np.zeros((H, W), np.float32); cv2.circle(disc, (cx, cy), R, 1.0, -1, cv2.LINE_AA)
    dg = np.exp(-(((xx - cx) / 130.0) ** 2 + ((yy - cy - 50) / 130.0) ** 2))
    img = img * (1 - disc[..., None]) + (np.array([10, 60, 110], np.float32) * dg[..., None] + 14) * disc[..., None]
    p = cv2.imread(str(A / e["photo"]), cv2.IMREAD_UNCHANGED).astype(np.float32)
    ph = int(R * 2.05); k = ph / p.shape[0]; p = cv2.resize(p, (round(p.shape[1] * k), ph), interpolation=cv2.INTER_AREA)
    px, py = cx - p.shape[1] // 2, cy + R - ph + 6; x0, x1 = max(0, px), min(W, px + p.shape[1]); sub = p[:, x0 - px:x1 - px]
    pa = sub[..., 3] / 255 * disc[py:py + ph, x0:x1]; reg = img[py:py + ph, x0:x1]; reg[:] = reg * (1 - pa[..., None]) + sub[..., :3] * pa[..., None]
    ring = np.zeros((H, W), np.float32); cv2.circle(ring, (cx, cy), R + 6, 1.0, 3, cv2.LINE_AA)
    img = img * (1 - ring[..., None]) + hot * ring[..., None]
    put_text(img, f"{e['first']} {e['last']}", fb, 36, W // 2, 632, WHITE, "c")
    put_text(img, s["caption_title"], fi, 28, W // 2, 690, WHITE, "c", max_w=900)
    d0 = dt.date.fromisoformat(ch["date"])
    old = f"{DNI[d0.weekday()]} {d0.day}.{d0.month:02d} • {ch['time']}"
    if added:
        put_text(img, "TERMIN:", fb, 20, W // 2, 800, GREY, "c")
        put_text(img, f"{old} (PL)", fb, 50, W // 2, 836, YEL, "c", max_w=940)
        put_text(img, "DOŁĄCZ NA ŻYWO!", fb, 26, W // 2, 930, WHITE, "c")
        img = theme_overlay(img, dt.datetime.now(ZoneInfo("Europe/Warsaw")).date())
        cv2.imwrite(str(out_path), np.clip(img, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
        return out_path
    put_text(img, "BYŁO:", fb, 20, W // 2, 776, GREY, "c")
    w = put_text(img, old, fb, 34, W // 2, 812, GREY, "c")
    ln = np.zeros((H, W), np.float32); cv2.line(ln, (W // 2 - w // 2 - 8, 830), (W // 2 + w // 2 + 8, 830), 1.0, 4, cv2.LINE_AA)
    img = img * (1 - ln[..., None]) + RED * ln[..., None]
    if moved:
        d1 = dt.date.fromisoformat(ch["new_date"])
        put_text(img, "NOWY TERMIN:", fb, 20, W // 2, 892, GREY, "c")
        put_text(img, f"{DNI[d1.weekday()]} {d1.day}.{d1.month:02d} • {ch['new_time']} (PL)", fb, 46, W // 2, 928, YEL, "c", max_w=940)
    else:
        put_text(img, "PRZEPRASZAMY ZA ZMIANĘ", fb, 26, W // 2, 910, WHITE, "c")
    img = theme_overlay(img, dt.datetime.now(ZoneInfo("Europe/Warsaw")).date())
    cv2.imwrite(str(out_path), np.clip(img, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
    return out_path


def change_caption(ch, cfg):
    s = cfg["sessions"][ch["session"]]; e = cfg["educators"][s["who"]]
    d0 = dt.date.fromisoformat(ch["date"])
    old = f"{DNI[d0.weekday()].capitalize()}, {d0.day} {MIES[d0.month-1].lower()} • {ch['time']}"
    if ch["action"] == "add":
        L = ["📢 DODATKOWA SESJA NA ŻYWO!", "", f"{s['emoji']} {s['caption_title']}", f"{e['role']} {e['full']}", "",
             f"📅 {old} (PL)", "", s["desc"], "", f"🔗 {e['link']}", "", "Przypomnienia wyślemy godzinę i 5 minut przed startem. Do zobaczenia! 🔥"]
    elif ch["action"] == "move":
        d1 = dt.date.fromisoformat(ch["new_date"])
        new = f"{DNI[d1.weekday()].capitalize()}, {d1.day} {MIES[d1.month-1].lower()} • {ch['new_time']} (PL)"
        L = ["📢 ZMIANA TERMINU SESJI", "", f"{s['emoji']} {s['caption_title']}", f"{e['role']} {e['full']}", "",
             f"❌ Było: {old}", f"✅ Nowy termin: {new}", "", f"🔗 {e['link']}", "", "Do zobaczenia w nowym terminie! 🔥"]
    else:
        L = ["📢 SESJA ODWOŁANA", "", f"{s['emoji']} {s['caption_title']}", f"{e['role']} {e['full']}", "",
             f"❌ {old}", "", "Przepraszamy za zmianę – kolejne sesje zgodnie z grafikiem."]
    return "\n".join(L)


LATE_OK = {"daily": dt.timedelta(minutes=120), "h1": dt.timedelta(minutes=10), "m5": dt.timedelta(minutes=4)}


def build(ev, out):
    when, key, kind, items = ev
    date = when.date()
    jpg = out / f"LKG_{key}.jpg"
    if kind == "change":
        cfg = json.loads((ROOT / "schedule.json").read_text(encoding="utf-8"))
        change_poster(items[0], cfg, jpg)
        cap = change_caption(items[0], cfg)
    elif kind == "daily":
        make_poster(date, items, jpg)
        cap = make_caption(date, items)
    else:
        custom = items[0][2].get("h1_image") if kind == "h1" else None
        if custom and (A / custom).exists():
            import shutil
            shutil.copy(A / custom, jpg)
        else:
            make_reminder_poster(date, items[0], kind, jpg)
        cap = make_reminder_caption(kind, items[0])
    (out / f"LKG_{key}.txt").write_text(cap, encoding="utf-8")
    return jpg, cap


def changes_only(cfg, out, send):
    state_f = ROOT / "state" / "sent.json"
    sent = json.loads(state_f.read_text()) if state_f.exists() else []
    today = dt.datetime.now(TZ).date()
    for ch in cfg.get("changes", []):
        key = f"change_{ch['id']}"
        if key in sent or dt.date.fromisoformat(ch.get("new_date", ch["date"])) < today:
            continue
        jpg, cap = build((dt.datetime.now(TZ), key, "change", [ch]), out)
        if send:
            if not os.environ.get("TELEGRAM_BOT_TOKEN"):
                print("Brak tokena."); return
            tg_send(jpg, cap)
        sent.append(key); state_f.write_text(json.dumps(sent[-200:], indent=0))
        print("WYSŁANO" if send else "(test)", key)
        if os.environ.get("GITHUB_ACTIONS"):
            import subprocess
            subprocess.run(f'git add state/sent.json && git commit -qm "sent {key}" && git pull -q --rebase && git push -q', shell=True)


def cron(cfg, out, send, ahead_min):
    """Tryb dla GitHub Actions: wyślij zaległe/zbliżające się zdarzenia, raz każde."""
    import time
    state_f = ROOT / "state" / "sent.json"
    state_f.parent.mkdir(exist_ok=True)
    sent = json.loads(state_f.read_text()) if state_f.exists() else []
    now = dt.datetime.now(TZ)
    evs = events_for(now.date(), cfg)
    for ch in cfg.get("changes", []):
        last = dt.date.fromisoformat(ch.get("new_date", ch["date"]))
        if f"change_{ch['id']}" not in sent and last >= now.date():
            evs.insert(0, (now, f"change_{ch['id']}", "change", [ch]))
    todo = [e for e in evs if e[1] not in sent and now - LATE_OK.get(e[2], dt.timedelta(minutes=30)) <= e[0] <= now + dt.timedelta(minutes=ahead_min)]
    print("Do wysłania:", [f"{e[0]:%H:%M} {e[1]}" for e in todo])
    for ev in todo:
        wait = (ev[0] - dt.datetime.now(TZ)).total_seconds()
        if wait > 0:
            print(f"Czekam {wait/60:.1f} min do {ev[0]:%H:%M} ({ev[1]})")
            time.sleep(wait)
        if os.environ.get("GITHUB_ACTIONS") and ev[2] != "change":
            import subprocess
            subprocess.run("git pull -q --rebase", shell=True)
            cfg = json.loads((ROOT / "schedule.json").read_text(encoding="utf-8"))
            sent = json.loads(state_f.read_text()) if state_f.exists() else []
            fresh = {e[1]: e for e in events_for(ev[0].date(), cfg)}
            if ev[1] not in fresh or ev[1] in sent:
                print("Pominięte (zmiana w grafiku):", ev[1]); continue
            ev = fresh[ev[1]]
        jpg, cap = build(ev, out)
        if send and not os.environ.get("TELEGRAM_BOT_TOKEN"):
            print("Brak tokena – nic nie wysyłam."); return
        if send:
            tg_send(jpg, cap)
        print("WYSŁANO" if send else "(test) gotowe", ev[1])
        sent.append(ev[1])
        state_f.write_text(json.dumps(sent[-200:], indent=0))
        if os.environ.get("GITHUB_ACTIONS"):
            import subprocess
            subprocess.run(f'git add state/sent.json && git commit -qm "sent {ev[1]}" && git pull -q --rebase && git push -q', shell=True)
    if not todo:
        print(f"{now:%Y-%m-%d %H:%M} PL – nic do wysłania.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--cron", action="store_true", help="tryb automatyczny (GitHub Actions)")
    ap.add_argument("--ahead", type=int, default=12, help="ile minut do przodu obsłużyć w trybie --cron")
    ap.add_argument("--changes", action="store_true", help="wyślij tylko komunikaty o przeniesieniach/odwołaniach")
    ap.add_argument("--all", action="store_true", help="wygeneruj wszystkie grafiki dnia (podgląd)")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    now = dt.datetime.now(TZ)
    cfg = json.loads((ROOT / "schedule.json").read_text(encoding="utf-8"))
    out = ROOT / a.out
    out.mkdir(exist_ok=True)
    if a.changes:
        return changes_only(cfg, out, a.send)
    if a.cron:
        return cron(cfg, out, a.send, a.ahead)
    date = dt.date.fromisoformat(a.date) if a.date else now.date()
    if a.all:
        for ev in events_for(date, cfg):
            print(ev[0].strftime("%H:%M"), build(ev, out)[0])
        return
    items = sessions_for(date, cfg)
    if not items:
        print(f"{date}: brak zajęć – nic nie wysyłam.")
        return
    jpg = make_poster(date, items, out / f"LKG_plan_zajec_{date.isoformat()}.jpg")
    cap = make_caption(date, items)
    (out / f"LKG_plan_zajec_{date.isoformat()}.txt").write_text(cap, encoding="utf-8")
    print(jpg)
    print(cap)
    if a.send:
        tg_send(jpg, cap)
        print("Wysłano na Telegram.")


if __name__ == "__main__":
    main()
