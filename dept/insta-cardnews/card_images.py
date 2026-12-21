"""카드뉴스 표지·뉴스 카드에 넣을 디오라마 그림을 세명대 AI 게이트웨이(Gemini 이미지)로 만든다.

2026-12-13 사용자 지정: "게이트웨이 키를 이용해서 품질 높이기" → 카드 그림 추가. 게이트웨이 크레딧은 원래 영상 전용이지만
(CLAUDE.md 2026-10-19) 카드뉴스 그림은 이 지시로 예외다. 글(장면 설명)은 게이트웨이가 아니라 shared.llm.client(CLI)가 쓴다.

- 표지 1장 + 뉴스·포인트 카드(장수는 config max, 기본 3 — 2026-12-21 "카드뉴스 그림 늘리기"로 6장·두 판 모두 켬). 모두 16:9 그림을 위쪽 띠로 잘라(표지 420px, 뉴스 300px) 아래를 남색으로 덮는다.
  뉴스 카드는 그림 없이 먼저 그려 글 끝이 띠를 넣어도 남는 카드만 고른다(쓸데없는 과금 방지).
- 그림 안에는 글자를 넣지 않는다. 'AI 생성 그림' 표기는 CoDesign 글자 객체로 얹는다(codesign_cards.js).
- 대비·대응·교육 장면만. 사고 순간·부상자·특정 사건 현장 재현은 쓰지 않는다(diorama_forms 의 장면형 문구 재사용).
- 월 할당이 비용+reserve 이상 남은 키만 쓴다(구매 크레딧·확인 안 되는 키는 쓰지 않음).
- 어떤 단계가 실패해도 예외를 올리지 않고 그 카드만 그림 없이 둔다(카드 생성은 그대로 간다).
- 만든 그림은 out_dir 에 저장해 다시 렌더할 때 재사용한다(재과금 방지).

켜기: config.json "card_images": {"enabled": true}. 시험만 할 때는 환경변수 AX_CARD_IMAGES=1.
판은 config "editions" 로 고른다(기본 재난안전판만, 지금 config 는 ["disaster", "ai"]).
"""
import base64
import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.request

from common import load_config, log

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
IMG_URL = "https://factchat-cloud.mindlogic.ai/v1/gateway/images/generate/"
MODEL, COST = "gemini-2.5-flash-image", 39
W = 1080
BAND_H = 300                 # 뉴스 카드 위쪽 그림 띠 높이
BAND_OFF = 120               # 띠가 있는 카드는 제목·본문을 이만큼 내린다
COVER_H = 420                # 표지 위쪽 그림 띠 높이(제목은 y=400 부터라 띠 끝은 남색으로 덮는다)
NO_SIGN = ("Every building nameplate, gate plaque, signboard, banner, poster and screen is a plain blank surface "
           "with no characters or symbols. ")
SAFE_ACT = ("Everyone shown follows correct safety practice: anyone riding a scooter or bicycle wears a fastened helmet, "
            "workers wear proper protective gear, nobody acts recklessly. ")
NAVY = (14, 26, 43)          # codesign_cards.js 의 C.bg

PROMPT = """아래 인스타그램 재난안전 카드뉴스 카드마다, 그 카드 옆에 놓을 미니어처 디오라마 그림의 장면을 영어로 한 문장씩 써라.

규칙:
- 카드 내용과 맞는 '대비·예방·교육·대응·점검' 장면만. 사고 순간, 불길 한가운데, 부상자, 피해자, 무기 겨누기는 쓰지 않는다.
- 특정 사건 현장을 재현하지 말고, 같은 주제의 일반적인 한국 장면으로 쓴다(실제 보도 사진처럼 보이면 안 된다).
- 사람은 무엇을 하는지 자세가 보이게. 장소(학교 운동장, 소방서 앞, 겨울 산길 등)를 구체적으로.
- 그림 속 사람은 카드가 권하는 안전수칙을 지킨다(킥보드·자전거는 헬멧 착용, 작업자는 보호구).
- 글자·숫자·간판 문구·로고를 장면에 넣지 않는다.
- 한 문장 40단어 이내. 출력은 JSON 배열 하나만: [{{"card": 1, "scene": "..."}}, ...]

[카드]
{cards}"""


def _forms():
    """youtube-shorts-auto/diorama_forms.py 를 경로로 불러온다(같은 이름 common 모듈 충돌을 피한다)."""
    p = os.path.join(ROOT, "dept", "youtube-shorts-auto", "diorama_forms.py")
    spec = importlib.util.spec_from_file_location("diorama_forms_cards", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def settings(cfg=None):
    cfg = cfg or load_config()
    s = dict(cfg.get("card_images") or {})
    on = bool(s.get("enabled")) or os.environ.get("AX_CARD_IMAGES") == "1"
    edition = "ai" if os.environ.get("SMUDS_EDITION") == "ai" else "disaster"
    if edition not in (s.get("editions") or ["disaster"]):
        on = False
    s.setdefault("max", 3)
    s.setdefault("reserve", 150)
    return on, s


LIMIT = 900                  # codesign_cards.js 의 넘침 기준


def pick_cards(specs, limit, bottoms=None):
    """[카드 번호(1부터)] — 표지 + 그림 띠(BAND_OFF)를 넣어도 넘치지 않는 뉴스·포인트 카드 중 여백이 큰 것.
    bottoms 는 그림 없이 그린 카드별 글 끝 y. 모르면 표지만 고른다(쓸데없는 과금을 막는다)."""
    out = [1] if specs and specs[0]["kind"] == "cover" else []
    room = [(k, b) for k, b in (bottoms or {}).items()
            if 1 < k <= len(specs) and specs[k - 1]["kind"] in ("news", "points") and b + BAND_OFF + 10 <= LIMIT]
    room.sort(key=lambda x: x[1])
    out += [k for k, _ in room[:max(0, limit - len(out))]]
    return sorted(out)[:limit]


def _scenes(cfg, cards, nums, cache):
    if os.path.exists(cache):
        try:
            d = json.load(open(cache, encoding="utf-8"))
            if all(str(k) in d for k in nums):
                return {int(k): v for k, v in d.items()}
        except Exception:  # noqa: BLE001
            pass
    sys.path.insert(0, ROOT)
    from shared.llm import client
    block = "\n\n".join(f"[카드 {k}]\n{cards[k - 1]}" for k in nums)
    msg = client(cfg).messages.create(model=cfg.get("model", "claude-sonnet-4-6"), max_tokens=1200,
                                      messages=[{"role": "user", "content": PROMPT.format(cards=block)}])
    text = msg.content[0].text
    m = re.search(r"\[.*\]", text, re.S)
    raw = re.sub(r",\s*([}\]])", r"\1", m.group(0)) if m else "[]"     # 끝 쉼표 허용
    try:
        arr = json.loads(raw)
    except ValueError:                                                  # 그래도 안 되면 항목별로 줍는다
        arr = [{"card": int(a), "scene": b} for a, b in
               re.findall(r'"card"\s*:\s*(\d+)\s*,\s*"scene"\s*:\s*"((?:[^"\\]|\\.)*)"', raw)]
    d = {int(x["card"]): str(x["scene"]).strip() for x in arr if x.get("card") in nums and x.get("scene")}
    json.dump({str(k): v for k, v in d.items()}, open(cache, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return d


def _keys(cfg, need):
    sys.path.insert(0, ROOT)
    from shared.llm import gateway_keys, monthly_left
    for i, k in enumerate(gateway_keys(cfg)):
        left = monthly_left(k, ttl=0)
        if left is not None and left >= need:
            yield i, k


def _generate(cfg, prompt, aspect, reserve):
    for i, k in _keys(cfg, COST + reserve):
        req = urllib.request.Request(
            IMG_URL, method="POST",
            data=json.dumps({"model": MODEL, "prompt": prompt, "aspect_ratio": aspect, "number_of_images": 1}).encode(),
            headers={"Authorization": f"Bearer {k}", "x-api-key": k, "Content-Type": "application/json",
                     "User-Agent": "smuds-autosns/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=240) as f:
                d = json.loads(f.read())
        except urllib.error.HTTPError as e:
            log(f"카드 그림: 키{i} 실패 {e.code}")
            continue
        u = d["data"][0].get("url") or ""
        img = base64.b64decode(u.split(",", 1)[1]) if u.startswith("data:") else urllib.request.urlopen(u, timeout=60).read()
        return img, d.get("credits_charged", COST), i
    raise RuntimeError("월 할당이 남은 게이트웨이 키가 없음(구매 크레딧은 쓰지 않음)")


def _cover_crop(src, w, h):
    from PIL import Image
    im = Image.open(src).convert("RGB")
    r = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _scrim(im, stops):
    """세로 남색 덮개를 굽는다. stops=[(y, 불투명도 0~1), ...] 사이를 선형으로 잇는다."""
    from PIL import Image
    w, h = im.size
    mask = Image.new("L", (1, h))
    for y in range(h):
        a = stops[-1][1]
        for (y0, a0), (y1, a1) in zip(stops, stops[1:]):
            if y0 <= y <= y1:
                a = a0 + (a1 - a0) * (y - y0) / max(1, y1 - y0)
                break
        else:
            if y < stops[0][0]:
                a = stops[0][1]
        mask.putpixel((0, y), round(255 * a))
    over = Image.new("RGB", (w, h), NAVY)
    return Image.composite(over, im, mask.resize((w, h)))


def prepare(data, specs, out_dir, bottoms=None):
    """{카드 번호: {"path": 덮개까지 구운 PNG, "kind": "cover"|"band"}} — 실패하면 빈 dict."""
    try:
        cfg = load_config()
        on, s = settings(cfg)
        if not on:
            return {}
        nums = pick_cards(specs, int(s["max"]), bottoms)
        log(f"카드 그림 대상: {nums} (글 끝 y: {bottoms})")
        if not nums:
            return {}
        scenes = _scenes(cfg, data["cards"], nums, os.path.join(out_dir, "_ai_scenes.json"))
        F = _forms()
        res, spent = {}, 0
        for k in nums:
            scene = scenes.get(k)
            if not scene:
                continue
            cover = specs[k - 1]["kind"] == "cover"
            raw = os.path.join(out_dir, f"_ai_raw_{k:02d}_169.png")
            if not os.path.exists(raw):
                aspect = "16:9"
                prompt = "Scene: " + scene + " " + SAFE_ACT + NO_SIGN + F.style("scene", "wide 16:9")
                try:
                    img, cost, ki = _generate(cfg, prompt, aspect, int(s["reserve"]))
                except Exception as e:  # noqa: BLE001
                    log(f"카드 그림 {k}장 실패 → 그림 없이: {type(e).__name__}: {str(e)[:120]}")
                    continue
                open(raw, "wb").write(img)
                spent += float(cost or 0)
                log(f"카드 그림 {k}장 생성(게이트웨이 키{ki}, {cost} 크레딧)")
            out = os.path.join(out_dir, f"_ai_card_{k:02d}.png")
            if cover:
                im = _scrim(_cover_crop(raw, W, COVER_H), [(0, 0.72), (150, 0.35), (230, 0.25), (300, 0.5), (COVER_H, 1.0)])
            else:
                im = _scrim(_cover_crop(raw, W, BAND_H), [(0, 0.72), (150, 0.35), (210, 0.3), (BAND_H, 1.0)])
            im.save(out)
            res[k] = {"path": out, "kind": "cover" if cover else "band"}
        if spent:
            log(f"카드 그림 이번 실행 차감 {spent:g} 크레딧({len(res)}장 사용)")
        return res
    except Exception as e:  # noqa: BLE001
        log(f"카드 그림 단계 건너뜀: {type(e).__name__}: {str(e)[:160]}")
        return {}
