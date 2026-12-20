"""큐넷 공지사항의 '출제기준 변경' 글을 지켜보다가 새 글이 있으면 학과 네이버 블로그(studs23) 공지사항에 올린다.
(2026-11-30 사용자 지정: "큐넷 공지사항 관련 글을 모니터링해서 학과 블로그에 게시 — 출제기준 변경이 있으면 글게시")

목록: https://www.q-net.or.kr/man004.do?id=man00401&gSite=Q  (출제 분류 notiType=40 + '출제기준' 제목 검색)
본문: 공지 상세 + 첨부 PDF(출제기준표) 글자. 첨부가 HWP 뿐이면 공지 본문과 첨부 이름만 쓴다.
글: 주 모형(claude CLI, shared/llm.py)이 공지·첨부에 있는 사실만으로 쓰고, shared/humanize.py 로 윤문한 뒤
    날짜·숫자가 원문에 있는지 검사해 없는 숫자가 나오면 발행하지 않는다.

    python qnet_criteria_watch.py --list            새 글 후보만 보기(아무것도 안 씀)
    python qnet_criteria_watch.py --seed            지금 목록을 모두 '본 글'로 기록(처음 한 번)
    python qnet_criteria_watch.py --dry [--seq N]   원고 작성 + 네이버 발행 직전 멈춤
    python qnet_criteria_watch.py --go  [--seq N]   실제 발행(한 번에 최대 2편)
상태: qnet_criteria_state.json  원고: drafts/qnet_criteria/
"""
import html
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
STATE = os.path.join(HERE, "qnet_criteria_state.json")
DRAFTS = os.path.join(HERE, "drafts", "qnet_criteria")
BASE = "https://www.q-net.or.kr/"
LIST_URL = BASE + "man004.do?id=man00401&gSite=Q&notiType=40"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TITLE_RE = re.compile(r"출제\s*기준")
MAX_PER_RUN = 2

sys.path.insert(0, HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from common import load_config, log  # noqa: E402


def _req(url, data=None, timeout=30):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=UA, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _text(s):
    s = re.sub(r"<(script|style).*?</\1>", " ", s, flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", "\n", s))
    s = re.sub(r"BODY\s*\{.*?\}|P\s*\{.*?\}|LI\s*\{.*?\}", " ", s, flags=re.S)
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\r\f\v]+", " ", s)).strip()


def fetch_list():
    """[(seq, 날짜, 제목)] — 출제 분류 1·2쪽 + '출제기준' 검색 1쪽, 제목에 '출제기준'이 든 것만."""
    out = {}
    queries = [{"notiType": "40", "page": p, "schText": "", "schType": ""} for p in (1, 2)]
    queries.append({"notiType": "10", "page": 1, "schText": "출제기준", "schType": "1"})
    for q in queries:
        url = BASE + "man004.do?id=man00401s01&gSite=Q&gId=&" + urllib.parse.urlencode(q)
        h = _req(url, data={}).decode("utf-8", "replace")
        for seq, t, d in re.findall(r"goNext\('(\d+)',\s*'\d+'\)\">(.*?)</a>.*?(\d{4}\.\d{2}\.\d{2})", h, re.S):
            title = re.sub(r"\s+", " ", _text(t)).replace("새글", "").replace("-->", "").strip()
            if TITLE_RE.search(title):
                out[seq] = (seq, d, title)
    return sorted(out.values(), key=lambda x: x[1], reverse=True)


def fetch_detail(seq):
    h = _req(BASE + "man004.do?id=man00402&gSite=Q&gId=",
             data={"page": "1", "BOARD_ID": "Q001", "ARTL_SEQ": seq, "schType": "", "schText": "", "notiType": "40"}
             ).decode("utf-8", "replace")
    a, b = h.find("<article"), h.find("</article>")
    body = _text(h[a:b] if a >= 0 else h)
    body = body.split("목록\n이전글")[0]
    files = re.findall(r"fileDownMan004\('([^']*)',\s*'([^']*)',\s*'(\d+)'\)", h)
    return body, files


def download(seq, fpath, fname, fseq):
    url = (BASE + "man004.do?id=man00402s01&gSite=Q&gId=&fileCode=R001&BOARD_ID=Q001"
           f"&ARTL_SEQ={seq}&filePath={fpath}&fileName={urllib.parse.quote(fname)}&fileSeq={fseq}&href=0")
    return _req(url, timeout=60)


def pdf_text(data, limit=14000):
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    t = "\n".join((p.extract_text() or "") for p in r.pages)
    return re.sub(r"[ \t]+", " ", t)[:limit]


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"seen": {}, "posted": {}}


def _save(s):
    json.dump(s, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


SYSTEM = """너는 세명대학교 재난안전학과 블로그 담당자다. 큐넷(한국산업인력공단) 공지사항의 출제기준 변경 안내를
학생들이 읽기 쉬운 블로그 글로 옮긴다.
반드시 지킬 것:
- 아래 [공지]와 [첨부] 글에 있는 사실만 쓴다. 과목·문항 수·시험 시간·적용 기간·날짜·숫자는 원문 그대로 옮기고, 없는 것은 쓰지 않는다.
- 이전 출제기준과 무엇이 달라졌는지는 원문에 비교가 있을 때만 쓴다. 없으면 '이전 기준과의 비교는 큐넷 출제기준 메뉴에서 확인'이라고만 쓴다.
- 합격 전략, 난이도 평가, 학원·교재 추천, 응시자 수 같은 원문 밖 내용은 넣지 않는다.
- 평서문 '~습니다'체. 과장·감탄·이모지 없이.
출력은 아래 JSON 하나만:
{"title": "블로그 제목(40자 안팎, 종목명과 '출제기준' 포함)",
 "summary": ["3줄 요약 1", "2", "3"],
 "intro": "도입 문단 2~3문장(어느 기관이 언제 무엇을 안내했는지)",
 "blocks": [{"heading": "소제목", "paragraph": "3~6문장"}, ... 3~5개],
 "faq": [{"q": "질문", "a": "답"}, ... 2~3개],
 "tags": ["태그", ... 6~9개, '#' 없이]}"""


def write_post(item, body, files, attach_text, cfg):
    sys.path.insert(0, ROOT)
    from shared.humanize_rules import HUMANIZE_KR
    from shared.llm import client
    seq, date, title = item
    user = (f"[공지 제목] {title}\n[등록일] {date}\n[공지]\n{body[:3000]}\n"
            f"[첨부 파일] {', '.join(f[1] for f in files) or '없음'}\n[첨부]\n{attach_text or '(PDF 첨부 없음)'}")
    c = client(cfg)
    msg = c.messages.create(model=cfg.get("model", "claude-sonnet-4-6"), max_tokens=4000,
                            system=SYSTEM + HUMANIZE_KR, messages=[{"role": "user", "content": user}])
    raw = msg.content[0].text.strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise RuntimeError("JSON 없음")
    d = json.loads(m.group(0))
    if len(d.get("blocks", [])) < 2 or len(d.get("summary", [])) < 2:
        raise RuntimeError("형식 미달")
    # 윤문(실패해도 계속). 숫자가 바뀐 조각은 polish_segments 가 원문으로 되돌린다.
    try:
        from shared.humanize import polish_segments
        paras = [b["paragraph"] for b in d["blocks"]]
        segs = polish_segments([d["intro"]] + paras, genre="블로그", cfg=cfg, log=log)
        d["intro"] = segs[0]
        for b, p in zip(d["blocks"], segs[1:]):
            b["paragraph"] = p
    except Exception as e:  # noqa: BLE001
        log(f"윤문 건너뜀: {type(e).__name__}")
    return d


def check_numbers(d, source):
    """글에 나온 숫자(연도·날짜·문항 수 등)가 원문에 모두 있는지. 없는 숫자 목록을 돌려준다."""
    text = json.dumps(d, ensure_ascii=False)
    src = re.sub(r"\s+", "", source)
    bad = []
    for n in set(re.findall(r"\d+(?:\.\d+)?", text)):
        if len(n) == 1 and n in "123456789":
            continue          # 1·2·3 같은 순번은 넘긴다
        if n not in src:
            bad.append(n)
    return sorted(bad)


def tidy(s):
    """윤문 뒤 남는 괄호 앞뒤 빈칸·'제 1회' 같은 띄어쓰기를 정리한다(2026-11-30 도시계획기사 글에서 발견)."""
    s = re.sub(r"\s+\(", "(", s)
    s = re.sub(r"\)\s+(?=[은는이가을를의으로와과에만도])", ")", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    return re.sub(r"제 (\d+)(회|과제|과목)", r"제\1\2", s)


def to_naver(d, item):
    seq, date, title = item
    body_all = " ".join(b["paragraph"] for b in d["blocks"])
    if re.search(r"기존|바뀝|변경 전|에서 .{0,20}(으로|로) (바뀌|줄|늘)", body_all):
        # 본문에 비교가 있으면 '비교는 큐넷에서 확인' 문장을 지운다(서로 어긋남)
        d["intro"] = re.sub(r"\s*이전 기준과의 비교는[^.]*\.", "", d["intro"])
    d["intro"] = tidy(d["intro"])
    blocks = [{"heading": b["heading"], "paragraph": tidy(b["paragraph"])} for b in d["blocks"]]
    d["summary"] = [tidy(x) for x in d["summary"]]
    faq = tidy("\n".join(f"Q. {f['q']}\nA. {f['a']}" for f in d.get("faq", [])[:3]))
    tags = ["세명대학교", "재난안전학과", "출제기준", "큐넷"] + [t.lstrip("#") for t in d.get("tags", [])]
    return {
        "title": d["title"], "category": "공지사항", "no_images": True, "no_banner": True,
        "summary": "\n".join(d["summary"][:3]), "intro": d["intro"], "news_blocks": blocks, "faq": faq,
        "outro": (f"출처: 큐넷(Q-Net) 공지사항 「{title}」({date} 등록), {LIST_URL} . "
                  "출제기준은 큐넷 공지와 첨부 파일이 기준이니 시험 준비 전에 원문을 꼭 확인해 주세요."),
        "tags": list(dict.fromkeys(tags))[:10],
    }


def verify_naver(title, tries=6):
    url = "https://m.blog.naver.com/api/blogs/studs23/post-list?categoryNo=0&itemCount=5&page=1"
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={**UA, "Referer": "https://m.blog.naver.com/studs23"})
            items = json.loads(urllib.request.urlopen(req, timeout=20).read())["result"]["items"]
            for p in items:
                if p.get("titleWithInspectMessage", "").strip() == title.strip():
                    return f"https://blog.naver.com/studs23/{p['logNo']}"
        except Exception:  # noqa: BLE001
            pass
        time.sleep(10)
    return None


def kakao(text):
    try:
        from shared.kakao_notify import notify
        notify(text[:190])
    except Exception:  # noqa: BLE001
        pass


def main(argv):
    mode = "--list"
    for m in ("--list", "--seed", "--dry", "--go"):
        if m in argv:
            mode = m
    only = argv[argv.index("--seq") + 1] if "--seq" in argv else None
    st = _state()
    items = fetch_list()
    if mode == "--seed":
        for seq, d, t in items:
            st["seen"].setdefault(seq, {"date": d, "title": t, "seeded": True})
        _save(st)
        print(f"본 글로 기록: {len(items)}건"); return 0
    new = [it for it in items if (only and it[0] == only) or (not only and it[0] not in st["seen"])]
    if mode == "--list" or not new:
        for it in (new if mode == "--list" else []):
            print(*it)
        log(f"큐넷 출제기준 공지: 목록 {len(items)}건, 새 글 {len(new)}건")
        return 0
    cfg = load_config()
    os.makedirs(DRAFTS, exist_ok=True)
    for item in new[:MAX_PER_RUN]:
        seq, date, title = item
        log(f"큐넷 출제기준 새 글: {seq} {date} {title}")
        body, files = fetch_detail(seq)
        att = []
        for fp, fn, fs in files:
            if fn.lower().endswith(".pdf"):
                try:
                    att.append(f"--- {fn} ---\n" + pdf_text(download(seq, fp, fn, fs)))
                except Exception as e:  # noqa: BLE001
                    log(f"첨부 읽기 실패 {fn}: {type(e).__name__}")
        attach_text = "\n".join(att)
        try:
            d = write_post(item, body, files, attach_text, cfg)
        except Exception as e:  # noqa: BLE001
            log(f"원고 작성 실패({seq}): {type(e).__name__}: {e}"); continue
        source = f"{title} {date} {body} {attach_text} 2026 2027"
        bad = check_numbers(d, source)
        data = to_naver(d, item)
        json.dump({"item": item, "post": data, "unverified_numbers": bad},
                  open(os.path.join(DRAFTS, f"{seq}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if bad:
            log(f"원문에 없는 숫자 {bad} — 발행하지 않음({seq}). 원고: drafts/qnet_criteria/{seq}.json")
            kakao(f"[큐넷 출제기준] '{title}' 원고에 원문에 없는 숫자 {bad} 가 있어 발행을 멈췄습니다.")
            continue
        from publish_naver import publish
        r = publish(dict(data), dry_run=(mode != "--go"))
        if mode != "--go":
            print("DRY 완료:", data["title"], r); continue
        url = verify_naver(data["title"])
        st["seen"][seq] = {"date": date, "title": title}
        st["posted"][seq] = {"date": date, "title": title, "post_title": data["title"], "url": url,
                             "at": time.strftime("%Y-%m-%d %H:%M")}
        _save(st)
        log(f"네이버 발행 {'확인' if url else '확인 못 함'}: {data['title']} {url or ''}")
        kakao(f"[큐넷 출제기준] 학과 블로그 게시: {data['title']}\n{url or '(글 목록에서 확인 못 함)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
