"""Codesign(IMG.LY CE.SDK) 으로 카드뉴스 PNG 를 만든다 — 2026-11-30 사용자 지정(자동 카드뉴스도 Codesign).

디자인은 기말고사 유의사항 카드뉴스 v2(짙은 남색 + 호박색, Pretendard 제목, KoPub 돋움 본문)를 틀로 삼고,
매주 문구만 바꿔 넣는다. Claude 를 부르지 않고 codesign-mcp 를 stdio 로 직접 띄워 edit/export 만 쓴다.
페이지 그리기는 codesign_cards.js, 줄바꿈은 여기서 실제 글꼴 폭으로 계산해 \\u2028 로 넣는다
(CE.SDK 는 한글을 단어 중간에서 끊는다).

인터페이스는 render_cards_local.make_cards 와 같다: make_cards(data) -> [png], data['images'] 채움.
글이 넘치는 쪽은 글자 크기를 줄여 다시 그린다. 실패하면 예외 → run_weekly 가 로컬 렌더러로 넘긴다.

  python render_cards_codesign.py posts/20261128_083207.json   # 시험(LOCALTEST_ 폴더에 저장)
"""
import asyncio
import json
import os
import re
import sys
import time

from common import POSTS_DIR, load_config, log
from render_cards_local import DEFAULT_FONT_DIR, EMOJI_RE, LOGO_SRC, _split

PKG = "@imgly/codesign-mcp@0.4.1"
JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "codesign_cards.js")
PRE_FILE, KOP_FILE = "Pretendard-Bold.otf", "KoPubWorld Dotum_Pro Bold.otf"
W, M = 1080, 96
LS = " "
CTA_RE = re.compile(r"자세한|프로필|참고|확인하세요|주목해|함께 지켜")
POINT_RE = re.compile(r"^(?:포인트\s*)?(\d+)\s*[.．:]\s*(.+)$")


# ── 줄바꿈 ──────────────────────────────────────────────
_fonts = {}


def _font(path, size):
    from PIL import ImageFont
    k = (path, size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(path, size)
    return _fonts[k]


def wrap(text, path, size, width):
    """문단(\\n)마다 단어 단위로 접어 줄 사이에 \\u2028 을 넣는다. 긴 단어만 글자 단위로 자른다."""
    f = _font(path, size)
    lim = width * 0.96                      # 글자 간격·렌더 차이 여유
    out = []
    for para in (text or "").split("\n"):
        lines, cur = [], ""
        for w in para.split():
            cand = f"{cur} {w}" if cur else w
            if f.getlength(cand) <= lim:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in w:                     # 한 단어가 한 줄보다 길 때
                if f.getlength(cur + ch) > lim and cur:
                    lines.append(cur)
                    cur = ""
                cur += ch
        if cur:
            lines.append(cur)
        out.append(LS.join(lines))
    return "\n".join(out)


def _strip_emoji(s):
    m = EMOJI_RE.match(s or "")
    return (s[m.end():] if m else (s or "")).strip()


# ── 카드 블록 → 페이지 명세 ───────────────────────────────
def _spec(i, n, block):
    _, title, paras = _split(block)
    title = _strip_emoji(title)
    sents = [s for p in paras for s in p]
    if i == 0:
        hl = []
        m = re.match(r"^(.{2,16}?)[,，]\s*", title)
        if m:
            hl = [m.group(1)]
        return {"kind": "cover", "title": title, "hl": hl, "body": "\n".join(sents[:3])}
    pts, rest = [], []
    for s in sents:
        m = POINT_RE.match(s)
        if m:
            pts.append({"title": m.group(2), "body": []})
        elif pts:
            pts[-1]["body"].append(s)
        else:
            rest.append(s)
    if len(pts) >= 2:
        return {"kind": "points", "heading": title, "mode": "list",
                "rows": [{"title": p["title"], "body": "\n".join(p["body"][:2])} for p in pts[:3]]}
    if i == n - 1:
        summary = [s for s in sents if not CTA_RE.search(s)]
        cta = [s for s in sents if CTA_RE.search(s)]
        return {"kind": "closing", "heading": title, "mode": "list",
                "rows": [{"body": s} for s in summary[:5]], "cta": " ".join(cta[:2])}
    if len(paras) > 1 and all(len(p) > 1 and len(p[0]) <= 16 for p in paras):
        return {"kind": "news", "heading": title, "mode": "rows",
                "rows": [{"title": p[0], "body": "\n".join(p[1:])} for p in paras[:4]]}
    groups = [sents[k:k + 2] for k in range(0, len(sents), 2)][:3]
    return {"kind": "news", "heading": title, "mode": "para", "rows": [{"body": "\n".join(g)} for g in groups]}


BASE = {"titleSize": 84, "bodySize": 32, "headSize": 60, "rowTitle": 34, "rowBody": 33, "listBody": 35,
        "rowGap": 26, "colW": 210}


def _layout(spec, n, scale, fd):
    """명세에 글자 크기·줄바꿈을 입힌다(scale 로 함께 줄인다)."""
    pre, kop = os.path.join(fd, PRE_FILE), os.path.join(fd, KOP_FILE)
    s = lambda k: max(18, round(BASE[k] * scale))
    P = {"n": n, "kind": spec["kind"]}
    if spec["kind"] == "cover":
        P.update(titleSize=s("titleSize"), bodySize=s("bodySize"), kicker=spec.get("kicker", ""), hl=spec["hl"],
                 title=wrap(spec["title"], pre, s("titleSize"), W - 2 * M),
                 body=wrap(spec["body"], kop, s("bodySize"), W - 2 * M))
        return P
    P.update(headSize=s("headSize"), heading=wrap(spec["heading"], pre, s("headSize"), W - 2 * M),
             mode=spec["mode"], rowGap=max(12, round(BASE["rowGap"] * scale)), colW=BASE["colW"])
    rows = []
    if spec["mode"] == "rows":
        P.update(titleSize=s("rowTitle"), bodySize=s("rowBody"))
        for r in spec["rows"]:
            rows.append({"title": wrap(r["title"], pre, P["titleSize"], P["colW"] - 30),
                         "body": wrap(r["body"], kop, P["bodySize"], W - M - (M + P["colW"]))})
    elif spec["mode"] == "list":
        P.update(titleSize=s("rowTitle"), bodySize=s("listBody") if spec["kind"] == "closing" else s("rowBody"))
        for r in spec["rows"]:
            rows.append({"title": wrap(r.get("title", ""), pre, P["titleSize"], W - 2 * M - 80),
                         "body": wrap(r.get("body", ""), kop, P["bodySize"], W - 2 * M - 80)})
    else:
        P.update(bodySize=s("rowBody"))
        rows = [{"body": wrap(r["body"], kop, P["bodySize"], W - 2 * M)} for r in spec["rows"]]
    P["rows"] = rows
    if spec.get("cta"):
        P["cta"] = wrap(spec["cta"], kop, 28, W - 2 * M)
    return P


# ── Codesign 호출 ────────────────────────────────────────
def _text(res):
    return "\n".join(getattr(c, "text", "") for c in res.content if getattr(c, "type", "") == "text")


async def _call(s, name, args):
    r = await s.call_tool(name, args)
    t = _text(r)
    if r.isError:
        raise RuntimeError(f"codesign {name} 실패: {t[:300]}")
    return t


def _white_logo(out_dir):
    from PIL import Image
    out = os.path.join(out_dir, "_logo_white.png")
    if not os.path.exists(out) and os.path.exists(LOGO_SRC):
        im = Image.open(LOGO_SRC).convert("RGBA")
        white = Image.new("RGBA", im.size, (255, 255, 255, 0))
        white.putalpha(im.getchannel("A"))
        white.save(out)
    return out if os.path.exists(out) else ""


_ORIG = "import { normalize } from 'node:path';"
_FIX = ("import { posix } from 'node:path';\n"
        "// AutoSNS 패치(2026-11-30, Windows): path.normalize 가 'assets/x' 를 'assets\\x' 로 바꿔\n"
        "// 'assets/' 허용 목록에 안 걸리고 workspace 글꼴·그림이 모두 404 가 된다.\n"
        "const normalize = (p) => posix.normalize(String(p).replace(/\\\\/g, '/'));")


def patch_npx_cache():
    """codesign-mcp 0.4.1 의 Windows 경로 버그를 npx 캐시마다 고친다(이미 고친 것은 건너뜀).
    캐시를 새로 받으면 패치가 사라지므로 매 실행 전에 부른다. 처음 받는 실행은 글꼴 로드가 실패해
    로컬 렌더러로 넘어가고, 다음 실행부터 고쳐진다."""
    import glob
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "npm-cache", "_npx")
    n = 0
    for f in glob.glob(os.path.join(root, "*", "node_modules", "@imgly", "codesign-mcp", "dist", "viewer",
                                    "resource-route.js")):
        s = open(f, encoding="utf-8").read()
        if _ORIG in s:
            if not os.path.exists(f + ".orig"):
                open(f + ".orig", "w", encoding="utf-8").write(s)
            open(f, "w", encoding="utf-8").write(s.replace(_ORIG, _FIX, 1))
            n += 1
    if n:
        log(f"codesign-mcp Windows 경로 패치 적용: {n}곳")


async def _render(specs, out_dir, fd, chip, title, imgs=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    cmd = "npx.cmd" if os.name == "nt" else "npx"
    params = StdioServerParameters(command=cmd, args=["-y", PKG, "stdio"], env={**os.environ, "IMGLY_DIAGNOSTICS_FILE": "false"})
    src = open(JS, encoding="utf-8").read()
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            add = lambda p: _call(s, "asset_add", {"source": {"path": p}})
            fonts = {"pre": json.loads(await add(os.path.join(fd, PRE_FILE)))["uri"],
                     "kop": json.loads(await add(os.path.join(fd, KOP_FILE)))["uri"]}
            logo = _white_logo(out_dir)
            logo_uri = json.loads(await add(logo))["uri"] if logo else ""
            # 게이트웨이 디오라마 그림(card_images.prepare, 2026-12-13). 넣으면 넘치는 카드는 글자를 줄이지 않고 그림을 뺀다.
            imgs = dict(imgs or {})
            img_uri = {}
            for k, v in list(imgs.items()):
                try:
                    img_uri[k] = json.loads(await add(v["path"]))["uri"]
                except Exception as e:  # noqa: BLE001
                    log(f"카드 그림 {k}장 등록 실패 → 그림 없이: {type(e).__name__}")
                    imgs.pop(k)
            total = len(specs)
            scale = {i + 1: 1.0 for i in range(total)}
            todo = list(range(1, total + 1))
            parent, pages, bottoms = None, {}, {}
            for attempt in range(5):
                D = {"fonts": fonts, "logo": logo_uri, "chip": chip, "total": total,
                     "pages": [_with_img(_layout(specs[k - 1], k, scale[k], fd), imgs.get(k), img_uri.get(k))
                               for k in todo]}
                code = f"const D = {json.dumps(D, ensure_ascii=False)};\n" + src
                args = {"parent": parent, "code": code, "render": False, "note": f"카드 {todo} (시도 {attempt + 1})"}
                if parent is None:
                    args["title"] = f"카드뉴스 {title[:40]}"
                t = await _call(s, "edit", args)
                parent = json.loads(t.split("\n", 1)[0])["revision"]
                m = re.search(r"CARDS (\[.*?\])", t)
                if not m:
                    raise RuntimeError(f"codesign 결과를 읽지 못함: {t[:300]}")
                res = json.loads(m.group(1))
                for x in res:
                    pages[x["n"]] = x["page"]
                    bottoms[x["n"]] = x["bottom"]
                todo = [x["n"] for x in res if x["over"]]
                if not todo:
                    break
                for k in todo:
                    if k in imgs:            # 그림 띠 때문에 넘쳤을 수 있다 → 같은 크기로 그림만 빼고 다시
                        imgs.pop(k)
                        log(f"Codesign 카드 {k}쪽 넘침 → 그림을 빼고 다시")
                        continue
                    scale[k] *= 0.9
                shrink = [k for k in todo if scale[k] < 1]
                if shrink:
                    log(f"Codesign 카드 {shrink}쪽 넘침 → 글자 {round(scale[shrink[0]] * 100)}%로 다시")
            if todo:
                log(f"Codesign 카드 {todo}쪽은 줄여도 조금 넘칩니다(그대로 씀)")
            pngs = []
            for k in range(1, total + 1):
                out = os.path.join(out_dir, f"{k:02d}.png")
                await _call(s, "export", {"format": "png", "revision": parent, "blockId": pages[k], "outPath": out})
                pngs.append(out)
            return pngs, parent, sorted(imgs), bottoms


def _with_img(P, info, uri):
    if info and uri:
        from card_images import BAND_H, BAND_OFF, COVER_H
        P["img"] = {"uri": uri, "kind": info["kind"], "h": BAND_H if info["kind"] == "band" else COVER_H,
                    "off": BAND_OFF if info["kind"] == "band" else 0}
    return P


def make_cards(data):
    cfg = load_config()
    fd = (cfg.get("local_render", {}) or {}).get("font_dir") or DEFAULT_FONT_DIR
    for f in (PRE_FILE, KOP_FILE):
        if not os.path.exists(os.path.join(fd, f)):
            raise FileNotFoundError(os.path.join(fd, f))
    cards = data["cards"]
    stamp = data.get("stamp") or time.strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(POSTS_DIR, f"cards_{stamp}")
    os.makedirs(out_dir, exist_ok=True)
    n = len(cards)
    specs = [_spec(i, n, c) for i, c in enumerate(cards)]
    ai = os.environ.get("SMUDS_EDITION") == "ai"
    chip = data.get("chip") or ("이번 주 AI 소식" if ai else "이번 주 재난안전 소식")
    d = re.match(r"(\d{4})(\d{2})(\d{2})", re.sub(r"^\D+", "", str(stamp)))
    specs[0]["kicker"] = data.get("kicker") or (f"{d.group(1)}.{d.group(2)}.{d.group(3)}" if d else time.strftime("%Y.%m.%d"))
    if os.name == "nt":
        patch_npx_cache()
    tout = (cfg.get("codesign", {}) or {}).get("timeout_sec", 600)
    run = lambda im: asyncio.run(asyncio.wait_for(_render(specs, out_dir, fd, chip, data.get("title") or "", im), tout))
    pngs, rev, used, bottoms = run({})
    # 게이트웨이 그림(2026-12-13): 그림 없이 그린 결과로 띠가 들어갈 카드만 골라 만든 뒤 다시 그린다.
    # 그림은 codesign 제한 시간 밖에서 만들고, 실패하면 처음 그린 카드를 그대로 쓴다.
    try:
        from card_images import prepare, settings
        imgs = prepare(data, specs, out_dir, bottoms) if settings()[0] else {}
    except Exception as e:  # noqa: BLE001
        log(f"카드 그림 건너뜀: {type(e).__name__}")
        imgs = {}
    if imgs:
        try:
            pngs, rev, used, _ = run(imgs)
        except Exception as e:  # noqa: BLE001
            log(f"그림 넣은 카드 렌더 실패 → 그림 없는 카드 사용: {type(e).__name__}: {str(e)[:120]}")
            pngs, rev, used, _ = run({})
    data["images"] = pngs
    data["codesign_revision"] = rev
    if used:
        data["ai_image_cards"] = used
    log(f"카드 PNG {len(pngs)}장 준비(Codesign, revision {rev}): {out_dir}")
    return pngs


if __name__ == "__main__":
    import glob
    files = sorted(glob.glob(os.path.join(POSTS_DIR, "*.json")))
    dd = json.load(open(sys.argv[1] if len(sys.argv) > 1 else files[-1], encoding="utf-8"))
    dd["stamp"] = "LOCALTEST_CS_" + str(dd.get("stamp", ""))
    print(make_cards(dd))
