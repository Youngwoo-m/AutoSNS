"""트렌드 소재 수집 — 지금 사람들이 찾는 재난·안전 주제를 모은다(2026-12-08).

fetch_news 가 config.news.trends.enabled=true 일 때 이 모듈의 collect_trends() 를 불러
(1) 검색어에 트렌드 용어를 더하고 (2) 같은 순위 기사끼리는 트렌드 용어가 든 쪽을 앞에 둔다.
순위(지역·사건성)는 바꾸지 않으므로 기존 선정 규칙은 그대로다. 소스마다 실패해도 나머지는 계속된다.

소스
  naver_datalab  네이버 검색어 트렌드(API HUB /search-trend/v1/search, news.naver_search 키 재사용).
                 재난 용어 목록을 5개씩 묶어 최근 3일 평균 / 앞선 14일 평균 비율(급등)을 본다.
                 비율은 요청 안에서만 상대값이라 묶음끼리 크기를 비교하지 않고, 급등 비율만 쓴다.
  google_trends  구글 트렌드 한국 일일 급상승 RSS(공식 API 없음, 비공식 피드). 재난 관련어가 든 것만.
  hackernews     hn.algolia.com 공개 API 의 첫 화면 글. 재난·GIS 관련 영어 제목만(GeoAI·영어 블로그 참고용).
  reddit         공식 OAuth 키가 있을 때만(환경변수 REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET). 키가 없으면 건너뜀.
                 키 없이 읽으면 403 이라 공개 주소로는 읽지 않는다.

결과는 하루 안에는 캐시(기본 3시간)해 같은 날 여러 번 돌아도 외부 호출을 늘리지 않는다.
"""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from xml.etree import ElementTree as ET

try:
    from common import log
except Exception:  # 단독 실행
    def log(msg):
        print(msg)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) smuds-autosns/1.0"
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "autosns_trends.json")
CACHE_TTL = 3 * 3600

# 네이버 검색어 트렌드로 급등을 볼 재난·안전 용어(5개씩 한 요청)
DATALAB_TERMS = ["산불", "지진", "태풍", "호우", "폭설", "한파", "폭염", "미세먼지", "화재", "침수",
                 "산사태", "붕괴", "가스누출", "정전", "감염병", "해일", "낙뢰", "싱크홀", "대형산불", "화학사고"]
HN_TERMS = ("wildfire", "earthquake", "flood", "typhoon", "hurricane", "tsunami", "landslide", "disaster",
            "heatwave", "blackout", "gis", "geospatial", "satellite", "remote sensing", "emergency")
REDDIT_SUBS = ("worldnews", "geospatial", "gis", "disaster", "emergencymanagement")


def _get(url, headers=None, data=None, timeout=15):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---------------------------------------------------------------- 네이버 데이터랩
def naver_datalab_trends(client_id, client_secret, terms=DATALAB_TERMS, recent_days=3, base_days=14,
                         min_surge=1.5, min_level=0.05, today=None):
    """급등한 재난 용어를 [{term, surge, level, source}] 로 돌려준다(급등 큰 순).

    surge = 최근 recent_days 일 평균 / 그 앞 base_days 일 평균(분모가 0이면 건너뜀).
    level = 최근 평균 / 같은 요청에서 가장 큰 값(0~1) — 거의 안 찾는 말의 잡음을 거른다.
    오늘 자료는 덜 모인 값이라 어제까지만 쓴다.
    """
    if not (client_id and client_secret):
        return []
    end = (today or date.today()) - timedelta(days=1)
    start = end - timedelta(days=recent_days + base_days - 1)
    url = "https://naverapihub.apigw.ntruss.com/search-trend/v1/search"
    headers = {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": client_secret,
               "Content-Type": "application/json"}
    out = []
    for i in range(0, len(terms), 5):
        chunk = terms[i:i + 5]
        body = json.dumps({"startDate": start.isoformat(), "endDate": end.isoformat(), "timeUnit": "date",
                           "keywordGroups": [{"groupName": t, "keywords": [t]} for t in chunk]}).encode("utf-8")
        try:
            res = json.loads(_get(url, headers, body).decode("utf-8"))
        except urllib.error.HTTPError as e:
            log(f"네이버 데이터랩 실패(HTTP {e.code})")
            if e.code in (401, 403, 429):      # 키·권한·한도 문제는 더 불러도 같다
                break
            continue
        except Exception as e:
            log(f"네이버 데이터랩 실패({type(e).__name__})")
            continue
        series = {}
        for g in res.get("results", []):
            vals = [float(d.get("ratio", 0)) for d in g.get("data", [])]
            series[g.get("title", "")] = vals
        peak = max((max(v) for v in series.values() if v), default=0) or 1
        for term, vals in series.items():
            if len(vals) < recent_days + 3:
                continue
            recent = vals[-recent_days:]
            base = vals[:-recent_days]
            rec_avg = sum(recent) / len(recent)
            base_avg = sum(base) / len(base) if base else 0
            if base_avg <= 0 or rec_avg / peak < min_level:
                continue
            surge = rec_avg / base_avg
            if surge >= min_surge:
                out.append({"term": term, "surge": round(surge, 2), "level": round(rec_avg / peak, 2),
                            "source": "naver_datalab"})
        time.sleep(0.2)
    out.sort(key=lambda x: -x["surge"])
    return out


# ---------------------------------------------------------------- 구글 트렌드
def google_trends_kr(relevant=None, limit=10):
    """한국 일일 급상승 검색어 중 재난 관련어가 든 것. relevant(제목)->bool 이 없으면 전부."""
    try:
        root = ET.fromstring(_get("https://trends.google.com/trending/rss?geo=KR"))
    except Exception as e:
        log(f"구글 트렌드 실패({type(e).__name__})")
        return []
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        traffic = ""
        news_titles = []
        for ch in it:
            tag = ch.tag.split("}")[-1]
            if tag == "approx_traffic":
                traffic = (ch.text or "").strip()
            elif tag == "news_item":
                for g in ch:
                    if g.tag.split("}")[-1] == "news_item_title":
                        news_titles.append((g.text or "").strip())
        text = " ".join([title] + news_titles)
        if relevant is None or relevant(text):
            # 용어 자체가 재난어일 때만 검색어로 쓴다(뉴스 제목에만 재난어가 든 건 참고 항목)
            out.append({"term": title, "traffic": traffic, "news": news_titles[:2], "source": "google_trends",
                        "term_relevant": bool(relevant(title)) if relevant else True})
    return out[:limit]


# ---------------------------------------------------------------- 해커뉴스
def hackernews_front(limit=10, terms=HN_TERMS):
    try:
        res = json.loads(_get("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=60").decode("utf-8"))
    except Exception as e:
        log(f"해커뉴스 실패({type(e).__name__})")
        return []
    out = []
    for h in res.get("hits", []):
        title = h.get("title") or ""
        low = title.lower()
        if any(t in low for t in terms):
            out.append({"term": title, "points": h.get("points", 0),
                        "link": h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                        "source": "hackernews"})
    out.sort(key=lambda x: -x["points"])
    return out[:limit]


# ---------------------------------------------------------------- 레딧(OAuth 키가 있을 때만)
def reddit_top(limit=10, subs=REDDIT_SUBS, terms=HN_TERMS):
    cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and secret):
        log("레딧 건너뜀(REDDIT_CLIENT_ID/SECRET 없음)")
        return []
    try:
        auth = base64.b64encode(f"{cid}:{secret}".encode()).decode()
        tok = json.loads(_get("https://www.reddit.com/api/v1/access_token",
                              {"Authorization": f"Basic {auth}"},
                              urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()).decode())
        bearer = {"Authorization": f"bearer {tok['access_token']}"}
    except Exception as e:
        log(f"레딧 인증 실패({type(e).__name__})")
        return []
    out = []
    for s in subs:
        try:
            res = json.loads(_get(f"https://oauth.reddit.com/r/{s}/top?t=day&limit=25", bearer).decode())
        except Exception as e:
            log(f"레딧 r/{s} 실패({type(e).__name__})")
            continue
        for c in res.get("data", {}).get("children", []):
            d = c.get("data", {})
            title = d.get("title", "")
            if any(t in title.lower() for t in terms):
                out.append({"term": title, "points": d.get("score", 0),
                            "link": "https://www.reddit.com" + d.get("permalink", ""), "source": "reddit"})
        time.sleep(0.5)
    out.sort(key=lambda x: -x["points"])
    return out[:limit]


# ---------------------------------------------------------------- 묶음
def _load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        if time.time() - c.get("t", 0) < CACHE_TTL:
            return c.get("data")
    except Exception:
        pass
    return None


def _save_cache(data):
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "data": data}, f, ensure_ascii=False)
    except Exception:
        pass


def collect_trends(tcfg, naver_key=None, relevant=None, use_cache=True):
    """tcfg: config.news.trends. naver_key: (client_id, client_secret).

    돌려주는 값: {"items": [...소스별 항목...], "terms": [한국어 트렌드 용어(급등 순)]}
    terms 는 한국어 소스(네이버 데이터랩, 구글 트렌드)만 담는다. 영어 소스는 참고 항목으로만 items 에 둔다.
    """
    if use_cache:
        cached = _load_cache()
        if cached is not None and cached.get("cfg") == tcfg:
            return cached["result"]
    items = []
    if tcfg.get("naver_datalab", True) and naver_key:
        items += naver_datalab_trends(naver_key[0], naver_key[1],
                                      min_surge=tcfg.get("min_surge", 1.5))
    if tcfg.get("google_trends", True):
        items += google_trends_kr(relevant=relevant)
    if tcfg.get("hackernews", True):
        items += hackernews_front(limit=tcfg.get("hn_max", 5))
    if tcfg.get("reddit", True):
        items += reddit_top(limit=tcfg.get("reddit_max", 5))
    terms = []
    for it in items:
        usable = it["source"] == "naver_datalab" or (it["source"] == "google_trends" and it.get("term_relevant"))
        if usable and it["term"] not in terms:
            terms.append(it["term"])
    result = {"items": items, "terms": terms[:tcfg.get("max_terms", 6)]}
    if use_cache:
        _save_cache({"cfg": tcfg, "result": result})
    return result


def trend_score(title, terms):
    """제목에 트렌드 용어가 몇 개 들었는지(많을수록 앞). 순위 동점 처리에만 쓴다."""
    t = title or ""
    return sum(1 for w in terms if w and w in t)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
    from common import load_config
    from shared.keyword_terms import is_disaster_relevant
    cfg = load_config().get("news", {})
    ns = cfg.get("naver_search", {})
    res = collect_trends(cfg.get("trends", {}), (ns.get("client_id"), ns.get("client_secret")),
                         relevant=is_disaster_relevant, use_cache=False)
    for it in res["items"]:
        print(it)
    print("terms:", res["terms"])
