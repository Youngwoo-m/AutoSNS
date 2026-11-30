"""티스토리 원본 글을 블로거·네이버에 '요약 + 원문 링크'로 싣는다(2026-11-30 사용자 지정).

사용자 결정: "티스토리를 원본으로 놓고, 네이버, 블로거를 요약으로 넣겠습니다. 기존 글도 수정해주세요."
같은 본문을 세 곳에 그대로 올리자 구글이 티스토리만 색인하고 블로그스팟 글과 홈페이지까지 색인에서 뺐다
(서치콘솔 URL 검사, 2026-11-30). 요약은 원문 블록을 그대로 골라 만든다 — 새 사실·문장을 짓지 않는다.
새로 넣는 글은 끝의 원문 안내 문구뿐이다.

고르는 블록(원문 순서 유지):
  1. 첫 소제목(h2) 앞의 그림 문단(배너)과 그 설명, 글자 문단 2개까지(합계 약 450자)
  2. '문제' 소제목 절 전체(기술사 글: 기출 표기·문제·배점). 쿠팡 수험서 칸은 keep_coupang 일 때만
  3. 나머지 소제목 목록 → "이 글에서 다루는 내용"
  4. 티스토리 원문 링크 상자

    from shared.crosspost_summary import summarize
    html = summarize(full_html, original_url, keep_coupang=True)
"""
import html as _html
import re
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# 요약 목록에 넣지 않는 소제목(원문 안내·부록 성격)
SKIP_HEADINGS = ("참고자료", "참고 자료", "출처", "따라쓰기", "답안지 요청", "함께 푸는", "문의", "태그")
MARK = "data-crosspost-summary"
INTRO_CHARS = 450


class _Blocks(HTMLParser):
    """최상위 블록을 (태그, 원문 조각) 으로 나눈다."""

    def __init__(self, src):
        super().__init__(convert_charrefs=True)
        self.src = src
        self.lines = [0]
        for m in re.finditer("\n", src):
            self.lines.append(m.end())
        self.depth = 0
        self.blocks = []
        self.start = None
        self.tag = None
        self.text_start = 0

    def _off(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        off = self._off()
        if self.depth == 0:
            self._flush_text(off)
            self.start, self.tag = off, tag
            if tag in VOID:
                end = off + len(self.get_starttag_text() or "")
                self.blocks.append((tag, self.src[off:end]))
                self.text_start = end
                return
        if tag not in VOID:
            self.depth += 1

    def handle_startendtag(self, tag, attrs):
        off = self._off()
        if self.depth == 0:
            self._flush_text(off)
            end = off + len(self.get_starttag_text() or "")
            self.blocks.append((tag, self.src[off:end]))
            self.text_start = end

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        self.depth = max(0, self.depth - 1)
        if self.depth == 0 and self.start is not None:
            off = self._off()
            end = self.src.find(">", off) + 1
            self.blocks.append((self.tag, self.src[self.start:end]))
            self.start = None
            self.text_start = end

    def _flush_text(self, off):
        t = self.src[self.text_start:off]
        if t.strip():
            self.blocks.append(("#text", t))


def blocks(src):
    p = _Blocks(src)
    p.feed(src)
    p.close()
    out = p.blocks
    # 본문 전체가 div 하나로 싸여 있으면 한 겹 벗긴다
    real = [b for b in out if b[0] != "#text" or b[1].strip()]
    if len(real) == 1 and real[0][0] in ("div", "article", "section"):
        inner = re.sub(r"^<[^>]+>", "", real[0][1], count=1)
        inner = re.sub(r"</\w+>\s*$", "", inner)
        return blocks(inner)
    return out


def text_of(fragment):
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


def is_summary(src):
    return MARK in (src or "")


def _is_coupang(frag):
    return "link.coupang.com" in frag


def _is_tagline(frag):
    t = text_of(frag)
    return bool(t) and all(w.startswith("#") for w in t.split())


def _is_problem(title):
    t = title.replace(" ", "")
    return t in ("문제", "기출문제", "오늘의문제") or (t.endswith("문제") and "요청" not in t and "제출" not in t)


def summarize(src, original_url, keep_coupang=False, site_label="티스토리"):
    """원문 HTML → 요약 HTML. original_url 은 티스토리 원문 주소."""
    if not original_url or not original_url.startswith("http"):
        raise ValueError("요약에는 원문(티스토리) 주소가 필요합니다")
    if is_summary(src):
        raise ValueError("이미 요약된 본문입니다")
    bl = blocks(src)
    # 소제목 단계: h2 가 있으면 h2, 없으면 h3(학과 네이버 브리핑은 h3 만 쓴다, 2026-11-30)
    lv = "h2" if any(t == "h2" for t, _ in bl) else "h3"
    heads = [i for i, (t, _) in enumerate(bl) if t == lv]
    first_h2 = heads[0] if heads else len(bl)

    picked = []
    # 1. 도입: 그림 문단은 모두, 글자 문단은 INTRO_CHARS 까지(최소 1개)
    chars = 0
    for tag, frag in bl[:first_h2]:
        if tag == "#text":
            continue
        if _is_coupang(frag) and not keep_coupang:
            continue
        has_img = "<img" in frag or "<figure" in frag
        t = text_of(frag)
        if has_img:
            picked.append(frag)
            continue
        if tag not in ("p", "blockquote") or not t:
            continue       # 신청 상자 같은 안내 div 는 요약에서 뺀다
        if chars and chars + len(t) > INTRO_CHARS:
            break
        picked.append(frag)
        chars += len(t)

    # 2. '문제' 절
    toc = []
    i = first_h2
    while i < len(bl):
        tag, frag = bl[i]
        if tag != lv:
            i += 1
            continue
        title = text_of(frag)
        j = i + 1
        while j < len(bl) and bl[j][0] != lv:
            j += 1
        if _is_problem(title) or (lv == "h3" and "요약" in title):
            picked.append(frag)
            for t2, f2 in bl[i + 1:j]:
                if t2 == "#text" or (_is_coupang(f2) and not keep_coupang):
                    continue
                if "<img" in f2 and not text_of(f2):
                    continue
                picked.append(f2)
        elif title and not any(k in title for k in SKIP_HEADINGS):
            toc.append(title)
        i = j

    if not any(text_of(f) for f in picked if "<img" not in f):
        # 도입 문단 없이 소제목으로 시작하는 글: 첫 소제목 절의 문단을 INTRO_CHARS 까지
        for k in heads:
            sec, n = [], 0
            for t2, f2 in bl[k + 1:]:
                if t2 == lv:
                    break
                t = text_of(f2)
                if t2 in ("p", "blockquote", "ul", "ol") and t and not _is_coupang(f2):
                    if n and n + len(t) > INTRO_CHARS:
                        break
                    sec.append(f2)
                    n += len(t)
            title = text_of(bl[k][1])
            if sec and not any(x in title for x in SKIP_HEADINGS + ("요청", "제출")):
                picked += [bl[k][1]] + sec
                toc = [x for x in toc if x != title]
                break
    if not any(text_of(f) for f in picked):
        raise ValueError("요약에 넣을 원문 문단을 찾지 못했습니다")
    u = _html.escape(original_url, quote=True)
    out = [f'<div {MARK}="1">']
    out += picked
    if toc:
        out.append("<h2>이 글에서 다루는 내용</h2>")
        out.append("<ul>" + "".join(f"<li>{_html.escape(t)}</li>" for t in toc[:12]) + "</ul>")
    out.append(
        '<div style="margin:24px 0;padding:16px 18px;border:2px solid #1f4e79;border-radius:8px;background:#f3f7fb">'
        f'<p style="margin:0 0 8px"><b>전체 글은 {site_label} 원문에서 볼 수 있어요.</b> '
        "여기에는 앞부분만 옮겼어요. 해설, 표, 그림, 첨부 자료는 원문에 있어요.</p>"
        f'<p style="margin:0"><a href="{u}" target="_blank" rel="noopener">{site_label} 원문 보기 → {u}</a></p>'
        "</div>")
    out.append("</div>")
    return "\n".join(out)


def summarize_local(body, title, original_url="", keep_coupang=True):
    """로컬 원고(블로거용)를 요약한다. 원문 주소가 없으면 티스토리 RSS 에서 같은 제목을 찾는다.

    못 찾으면 ValueError — 전체 본문을 블로거에 그대로 올리지 않는다(티스토리를 먼저 발행할 것)."""
    url = original_url or find_tistory_url(title)
    if not url:
        raise ValueError("티스토리 원문을 찾지 못했습니다. 티스토리에 먼저 발행하거나 --original-url 을 주세요"
                         "(본문 전체 발행은 --full)")
    return summarize(body, url, keep_coupang=keep_coupang), url


def find_tistory_url(title, blog="na-geoai"):
    """티스토리 RSS 에서 같은 제목 글 주소를 찾는다(발행 직후 블로거·네이버 요약용)."""
    import urllib.request
    req = urllib.request.Request(f"https://{blog}.tistory.com/rss", headers={"User-Agent": "Mozilla/5.0"})
    x = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    want = re.sub(r"\s+", " ", title).strip()
    for it in re.findall(r"<item>(.*?)</item>", x, re.S):
        t = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", it, re.S)
        if t and re.sub(r"\s+", " ", _html.unescape(t.group(1))).strip() == want:
            l = re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>", it, re.S)
            if l:
                return l.group(1).strip()
    return ""
