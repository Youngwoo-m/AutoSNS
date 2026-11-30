"""기사 사진이 없는 뉴스 블록의 대체 이미지를 Codesign(IMG.LY CE.SDK)으로 만든다 — 2026-12-01 사용자 지정.

사용자: "codesign 사용으로 바꿔줘요. gamma는 디자인이 맘에 안들어요."
Gamma(유료 크레딧, 매번 다른 테마)를 대신한다. 디자인은 인스타 카드뉴스 Codesign 판(짙은 남색 + 호박색,
Pretendard 제목, KoPub 돋움 본문)과 같은 틀의 16:9 한 장이다. 그림 생성 없이 글자·도형만 쓴다
(뉴스 사실을 그림으로 지어내지 않는다). Claude 를 부르지 않고 codesign-mcp 를 stdio 로 띄워 edit/export 만 쓴다.
줄바꿈은 실제 글꼴 폭으로 계산해 줄 구분 문자를 넣는다(CE.SDK 는 한글을 단어 중간에서 끊는다).

    python codesign_news_image.py posts/<글>.json      # 시험: 첫 뉴스 블록으로 한 장(posts/cs_news_TEST.png)
"""
import asyncio
import json
import os
import re
import sys
import time

from common import POSTS_DIR, load_config, log

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKG = "@imgly/codesign-mcp@0.4.1"
FONT_DIR = os.path.join(ROOT, "common", "assets", "FONTS")
PRE, KOP = os.path.join(FONT_DIR, "Pretendard-Bold.otf"), os.path.join(FONT_DIR, "KoPubWorld Dotum_Pro Bold.otf")
LOGO_SRC = os.path.join(ROOT, "common", "assets", "image", "SMU_logo.png")
W, H, M = 1600, 900, 110
LS = " "

JS = r"""
const PRE = { name: 'Pretendard', fonts: [{ uri: D.fonts.pre, subFamily: 'Bold', weight: 'bold', style: 'normal' }] };
const KOP = { name: 'KoPubWorld Dotum Bold', fonts: [{ uri: D.fonts.kop, subFamily: 'Bold', weight: 'bold', style: 'normal' }] };
await engine.design.font({ uri: PRE.fonts[0].uri });
await engine.design.font({ uri: KOP.fonts[0].uri });
const fP = { typeface: PRE, uri: PRE.fonts[0].uri }, fK = { typeface: KOP, uri: KOP.fonts[0].uri };
const hex = (h, a = 1) => ({ r: parseInt(h.slice(1,3),16)/255, g: parseInt(h.slice(3,5),16)/255, b: parseInt(h.slice(5,7),16)/255, a });
const C = { bg: '#0E1A2B', ink: '#FFFFFF', accent: '#F5B841', sub: '#8FA3BF', body: '#C9D4E3', rule: '#2A3B55' };
const W = D.W, H = D.H, M = D.M;
if (!(await engine.design.findByType('stack')).length) engine.scene.create('VerticalStack');
const stack = (await engine.design.findByType('stack'))[0];
for (const old of await engine.design.findByName('newsPage')) await engine.design.destroy(old);
const page = await engine.design.create({ type: 'page', name: 'newsPage', props: { width: W, height: H, fill: { type: 'color', color: { value: hex(C.bg) } } } }, { parent: stack });
let k = 0;
const mk = async (props) => {
  const name = 'el' + (k++);
  await engine.design.create({ type: props.text ? 'text' : 'graphic', name, props }, { parent: page });
  return (await engine.design.findByName(name))[0];
};
const T = (font, string, size, color, lh, extra = {}) => ({ font, weight: 'bold', string, fontSize: size + 'px', lineHeight: { visual: lh }, color, ...extra });
await mk({ width: 14, height: H, position: { x: 0, y: 0 }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.accent) } } });
await mk({ widthMode: 'Auto', heightMode: 'Auto', position: { x: M, y: 84 }, text: T(fP, D.chip, 30, hex(C.sub), 1.3) });
if (D.date) {
  const d = await mk({ widthMode: 'Auto', heightMode: 'Auto', position: { x: 1200, y: 84 }, text: T(fP, D.date, 30, hex(C.sub), 1.3, { letterSpacing: 0.04 }) });
  const dm = await engine.design.measure(d);
  await engine.design.setProps(d, { position: { x: W - M - dm.width, y: 84 } });
}
await mk({ width: 72, height: 9, position: { x: M, y: 196 }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.accent) } } });
const head = await mk({ widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y: 232 }, text: T(fP, D.heading, D.headSize, hex(C.ink), 1.22, { letterSpacing: -0.02 }) });
const hm = await engine.design.measure(head);
let y = hm.y + hm.height + 40;
if (D.body) {
  const b = await mk({ widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y }, text: T(fK, D.body, D.bodySize, hex(C.body), 1.55) });
  const bm = await engine.design.measure(b);
  y = bm.y + bm.height;
}
await mk({ width: W - 2*M, height: 2, position: { x: M, y: H - 150 }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.rule) } } });
if (D.logo) await mk({ width: 206, height: 57, position: { x: M, y: H - 118 }, shape: 'rect', fill: { type: 'image', uri: D.logo } });
const src = await mk({ widthMode: 'Auto', heightMode: 'Auto', position: { x: 900, y: H - 104 }, text: T(fK, D.source, 26, hex(C.sub), 1.3) });
const sm = await engine.design.measure(src);
await engine.design.setProps(src, { position: { x: W - M - sm.width, y: H - 104 } });
return { type: 'text', text: 'NEWS ' + JSON.stringify({ page, bottom: Math.round(y), over: y > H - 180 }) };
"""

_fonts = {}


def _font(path, size):
    from PIL import ImageFont
    if (path, size) not in _fonts:
        _fonts[(path, size)] = ImageFont.truetype(path, size)
    return _fonts[(path, size)]


def wrap(text, path, size, width, max_lines=0):
    """단어 단위로 접어 줄 사이에 LS 를 넣는다. max_lines 를 넘으면 마지막 줄을 '…'로 끝낸다."""
    f = _font(path, size)
    lim = width * 0.96
    lines, cur = [], ""
    for w in (text or "").split():
        cand = f"{cur} {w}" if cur else w
        if f.getlength(cand) <= lim:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = ""
        for ch in w:
            if f.getlength(cur + ch) > lim and cur:
                lines.append(cur)
                cur = ""
            cur += ch
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and f.getlength(lines[-1] + "…") > lim:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip(" ,.·") + "…"
    return LS.join(lines)


def _body(paragraph, limit=120):
    """본문 앞 문장들을 limit 자 안에서 문장 단위로 자른다(문장을 새로 쓰지 않는다)."""
    p = re.sub(r"\s+", " ", paragraph or "").strip()
    sents = re.split(r"(?<=[.!?다요])\s+", p)
    out = ""
    for s in sents:
        if len(out) + len(s) + 1 > limit:
            break
        out = f"{out} {s}".strip()
    return out or p[:limit]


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


def _patch_npx_cache():
    """인스타 카드뉴스(render_cards_codesign.py)와 같은 Windows 경로 패치. npx 캐시를 새로 받으면 사라져 매번 확인한다."""
    import glob
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "npm-cache", "_npx")
    for f in glob.glob(os.path.join(root, "*", "node_modules", "@imgly", "codesign-mcp", "dist", "viewer",
                                    "resource-route.js")):
        s = open(f, encoding="utf-8").read()
        if _ORIG in s:
            if not os.path.exists(f + ".orig"):
                open(f + ".orig", "w", encoding="utf-8").write(s)
            open(f, "w", encoding="utf-8").write(s.replace(_ORIG, _FIX, 1))
            log(f"codesign-mcp Windows 경로 패치 적용: {f}")


async def _render(D_base, out_png):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    def text(r):
        return "\n".join(getattr(c, "text", "") for c in r.content if getattr(c, "type", "") == "text")

    async def call(s, name, args):
        r = await s.call_tool(name, args)
        t = text(r)
        if r.isError:
            raise RuntimeError(f"codesign {name} 실패: {t[:300]}")
        return t

    cmd = "npx.cmd" if os.name == "nt" else "npx"
    params = StdioServerParameters(command=cmd, args=["-y", PKG, "stdio"],
                                   env={**os.environ, "IMGLY_DIAGNOSTICS_FILE": "false"})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            add = lambda p: call(s, "asset_add", {"source": {"path": p}})
            fonts = {"pre": json.loads(await add(PRE))["uri"], "kop": json.loads(await add(KOP))["uri"]}
            logo = _white_logo(os.path.dirname(out_png))
            logo_uri = json.loads(await add(logo))["uri"] if logo else ""
            parent, page, scale = None, None, 1.0
            for attempt in range(4):
                hs, bs = round(76 * scale), round(38 * scale)
                D = {**D_base, "fonts": fonts, "logo": logo_uri, "W": W, "H": H, "M": M, "headSize": hs, "bodySize": bs,
                     "heading": wrap(D_base["heading"], PRE, hs, W - 2 * M, max_lines=3),
                     "body": wrap(D_base["body"], KOP, bs, W - 2 * M, max_lines=4)}
                args = {"parent": parent, "code": f"const D = {json.dumps(D, ensure_ascii=False)};\n" + JS,
                        "render": False, "note": f"뉴스 대체 이미지(시도 {attempt + 1})"}
                if parent is None:
                    args["title"] = f"뉴스 이미지 {D_base['heading'][:30]}"
                t = await call(s, "edit", args)
                parent = json.loads(t.split("\n", 1)[0])["revision"]
                m = re.search(r"NEWS (\{.*?\})", t)
                if not m:
                    raise RuntimeError(f"codesign 결과를 읽지 못함: {t[:300]}")
                res = json.loads(m.group(1))
                page = res["page"]
                if not res["over"]:
                    break
                scale *= 0.9
            await call(s, "export", {"format": "png", "revision": parent, "blockId": page, "outPath": out_png})
            return out_png


def make_news_codesign_image(block, out_png=None):
    """뉴스 블록(heading·paragraph·source) → 16:9 PNG 경로. 실패하면 예외(호출 쪽이 이미지 없이 진행)."""
    cfg = load_config()
    for f in (PRE, KOP):
        if not os.path.exists(f):
            raise FileNotFoundError(f)
    src = block.get("source") or {}
    press = (src.get("title") or "").rsplit(" - ", 1)[1].strip() if " - " in (src.get("title") or "") else ""
    # 소제목 앞 이모지는 글꼴에 없어 빈 네모로 나온다 — 글자·숫자가 나올 때까지 떼어 낸다
    heading = re.sub(r"^[^\w\"'“‘(\[]+", "", (block.get("heading") or "").strip())
    D = {"chip": "세명대학교 재난안전학과  |  재난안전 뉴스", "date": src.get("published_str", "").replace("-", ".") or time.strftime("%Y.%m.%d"),
         "heading": heading, "body": _body(block.get("paragraph")),
         "source": f"출처: {press}" if press else "언론 보도 정리"}
    if not D["heading"]:
        raise ValueError("뉴스 제목이 없습니다")
    out_png = out_png or os.path.join(POSTS_DIR, f"cs_news_{time.strftime('%Y%m%d_%H%M%S')}_{abs(hash(D['heading'])) % 10000}.png")
    if os.name == "nt":
        _patch_npx_cache()
    tout = (cfg.get("codesign", {}) or {}).get("timeout_sec", 300)
    log(f"Codesign 뉴스 대체 이미지 생성: {D['heading'][:24]}")
    return asyncio.run(asyncio.wait_for(_render(D, out_png), tout))


if __name__ == "__main__":
    import glob
    files = sorted(glob.glob(os.path.join(POSTS_DIR, "*.json")))
    data = json.load(open(sys.argv[1] if len(sys.argv) > 1 else files[-1], encoding="utf-8"))
    blk = (data.get("news_blocks") or [{"heading": data.get("title"), "paragraph": data.get("summary", "")}])[0]
    print(make_news_codesign_image(blk, os.path.join(POSTS_DIR, "cs_news_TEST.png")))
