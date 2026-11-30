"""주간 실행 엔트리포인트: 글 생성 -> 발행. 작업 스케줄러가 이걸 호출한다.

요일별 에디션(카테고리) — 매일 1편씩. 요일마다 주제가 달라야 같은 뉴스가
반복되지 않는다(하루 걸러 같은 기사를 다루면 글도 검색도 손해다).
  월 → 진로·자격증 시리즈  화 → 산업·신기술판    수 → 재난안전판(지역 뉴스)
  목 → 재해영향평가판      금 → 진로·자격증 시리즈  토 → GeoAI판
  일 → 생활안전판

스케줄 실행은 '실제 발행'한다(dry_run=False 고정). config 의 dry_run 은 수동 테스트용
안전장치로 남겨두어, 실수로 publish_naver.py 를 직접 돌려도 발행되지 않게 한다.
"""
import os
from datetime import datetime

from common import log
from generate_content import NoNewsError


def _naver_post_url(title, blog_id="studs23"):
    """방금 올린 네이버 글 주소를 RSS 에서 제목으로 찾는다(발행기가 주소를 돌려주지 않는다). 못 찾으면 빈 문자열."""
    import re
    import time
    import urllib.request
    key = re.sub(r"\s+", "", title or "")[:25]
    if not key:
        return ""
    for _ in range(3):                          # 발행 직후엔 RSS 에 아직 없을 수 있어 잠깐 기다린다
        try:
            xml = urllib.request.urlopen(f"https://rss.blog.naver.com/{blog_id}.xml", timeout=20).read().decode("utf-8", "ignore")
            for it in re.findall(r"<item>(.*?)</item>", xml, re.S):
                t = re.search(r"<title><!\[CDATA\[(.*?)\]\]></title>", it, re.S)
                u = re.search(r"<link><!\[CDATA\[(.*?)\]\]></link>", it, re.S)
                if t and u and key in re.sub(r"\s+", "", t.group(1)):
                    return u.group(1).split("?")[0]
        except Exception:                       # noqa: BLE001
            pass
        time.sleep(20)
    return ""


# 월=0 … 일=6. None = 기본(재난안전판).
# 지역(제천·충북) 글이 전 채널에서 가장 반응이 좋다(유튜브 1위가 '제천 오소리',
# 블로그도 지역 기사 위주 글이 잘 읽힌다). 그래서 지역판을 주 3회로 둔다.
# "career" 는 뉴스 브리핑이 아니라 진로·자격증 시리즈를 네이버에 올린다
# (career_series_naver.py). 데이터랩으로 보니 자격증 검색량이 재난 브리핑의
# 40~100배인데 그 글이 블로거로만 나가고 있었다(2026-09-22 조사).
WEEKDAY_EDITIONS = {
    0: ["career"],      # 월 진로·자격증 시리즈
    1: ["industry"],    # 화 산업·신기술
    2: [None],          # 수 재난안전(제천·충북 지역)
    3: ["impact"],      # 목 재해영향평가
    4: ["career"],      # 금 진로·자격증 시리즈
    5: ["ai"],          # 토 GeoAI
    6: ["living"],      # 일 생활안전
}


def _editions_for_today():
    """오늘 발행할 에디션 목록(요일 고정 배치)."""
    return WEEKDAY_EDITIONS.get(datetime.now().weekday(), [None])


def _run_career():
    """진로·자격증 시리즈 1편을 네이버에 올린다(뉴스 생성 경로를 타지 않는다)."""
    log("----- [진로·자격증] 네이버 발행 시작 -----")
    import career_series_naver
    career_series_naver.main()
    log("----- [진로·자격증] 종료 -----")


def _run_one(edition):
    if edition == "career":
        return _run_career()
    # 에디션 전환은 SMUDS_EDITION 환경변수로(‑> load_config 가 매 호출 시 읽음)
    if edition:
        os.environ["SMUDS_EDITION"] = edition
    else:
        os.environ.pop("SMUDS_EDITION", None)
    # 매번 새로 import 하면 모듈 캐시로 같은 함수라, 함수 안에서 load_config 를 다시 부르는
    # generate/publish 는 바뀐 환경변수를 반영한다.
    from generate_content import generate
    from publish_naver import publish
    label = edition or "재난안전"
    log(f"----- [{label}] 생성·발행 시작 -----")
    data = generate()
    result = publish(data, dry_run=False)   # 스케줄은 항상 실제 발행
    # Blogger(구글 검색 색인용)에는 요약 + 네이버 원문 링크만 올린다(2026-11-30 사용자 지정) — 실패해도 네이버 발행에는 영향 없음
    blogger_url = ""
    naver_url = ""
    try:
        from post_blogger import publish as blogger_publish
        naver_url = _naver_post_url(data.get("title", ""))
        data["original_url"] = naver_url
        data["naver_crosspost"] = True
        br = blogger_publish(data, dry_run=False)
        blogger_url = br.get("url", "")
        log(f"Blogger: {br.get('status')} {blogger_url}")
    except Exception as e:
        log(f"Blogger 발행 건너뜀(네이버는 정상): {type(e).__name__}: {e}")
    log(f"----- [{label}] 종료: {result.get('status')} -----")
    try:                        # 카카오톡 발행 알림(실패 무시)
        from kakao_notify import notify
        naver_url = naver_url or _naver_post_url(data.get("title", ""))
        notify(f"[SMUDS 발행완료] 네이버 블로그 [{label}]\n{data.get('title','')}\n"
               f"상태: {result.get('status')}"
               + (f"\n+ Blogger: {blogger_url}" if blogger_url else ""),
               naver_url or blogger_url or "https://blog.naver.com")
    except Exception as e:
        log(f"카톡 알림 건너뜀: {type(e).__name__}")


def _notify_fallback(ed, why):
    try:
        from kakao_notify import notify
        notify(f"[SMUDS 대체 편성] 네이버 [{ed}] 판 뉴스 부족 → 지역 재난안전판으로 발행\n{why}",
               "https://blog.naver.com")
    except Exception:
        pass


def main():
    log("===== 주간 자동 포스팅 시작 =====")
    editions = _editions_for_today()
    ok = True
    for ed in editions:
        try:
            try:
                _run_one(ed)
            except NoNewsError as e:
                if ed is None:
                    raise
                # 산업·재해영향평가처럼 뉴스가 적은 판은 그날 기사가 없을 수 있다. 그날 글을
                # 비우지 않게 지역 재난안전판으로 바꿔 쓴다(9/3·9/10·9/22 결방 뒤 추가).
                log(f"[{ed}] {e} → 오늘은 지역 재난안전판으로 대체")
                _notify_fallback(ed, str(e))
                ed = None
                _run_one(None)
        except Exception as e:
            ok = False
            # 한 판이 실패해도 나머지 판은 계속 진행(목요일 2글 중 하나 실패 대비)
            log(f"===== 실패({ed or '재난안전'}): {e} =====")
    log(f"===== 전체 종료(성공={ok}) =====")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
