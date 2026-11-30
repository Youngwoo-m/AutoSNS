"""주간 실행 엔트리포인트: 카드 문구 생성 → Gamma 카드 PNG → 인스타 캐러셀 게시.
작업 스케줄러가 이걸 호출한다.

스케줄 실행만 '실제 게시'한다(dry_run=False 고정). 수동으로 post_instagram.py 를
직접 돌리면 항상 dry_run 이라 실수로 게시되지 않는다. (네이버 프로젝트의 실수 발행
사고를 교훈 삼은 안전장치)
"""
import json
import os
from datetime import datetime

from common import BASE_DIR, load_config, log

# 토요일(weekday()==5)엔 AI 뉴스판(수요일은 기본 재난안전판).
if datetime.now().weekday() == 5:
    os.environ["SMUDS_EDITION"] = "ai"
from generate_cards import generate
from post_instagram import post_carousel, post_reel


def _make_cards(data):
    """config.card_renderer 에 따라 카드 이미지를 만든다. 기본 'local'(KoPubWorld)."""
    renderer = load_config().get("card_renderer", "local")
    if renderer == "codesign":
        # 2026-11-30 사용자 지정: 자동 카드뉴스도 Codesign 디자인. 실패하면 로컬 렌더러로 넘긴다.
        try:
            from render_cards_codesign import make_cards as cs_make
            log("카드 렌더러: Codesign")
            return cs_make(data)
        except Exception as e:
            log(f"Codesign 카드 실패 → 로컬 렌더러로: {type(e).__name__}: {str(e)[:200]}")
            renderer = "local"
    if renderer == "gamma":
        from gamma_make import make_cards
        log("카드 렌더러: Gamma")
    else:
        # 2~3장을 숫자·흐름·비교 인포그래픽으로(숫자는 출처 제목과 값으로 대조). 실패해도 일반 카드.
        try:
            from infographic import plan
            plan(data)
        except Exception as e:
            log(f"인포그래픽 설계 건너뜀: {type(e).__name__}: {str(e)[:80]}")
        from render_cards_local import make_cards
        log("카드 렌더러: 로컬(KoPubWorld)")
    return make_cards(data)


# 오늘 이미 게시했는지 기록(같은 날 재실행·kickstart 로 같은 글이 두 번 올라가는 것을 막는다).
RUN_STATE = os.path.join(BASE_DIR, "run_weekly_state.json")
DONE_STATUSES = ("published", "shared_unconfirmed", "emailed")  # 미확인도 올라갔을 수 있어 재게시하지 않는다


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _already_posted_today():
    try:
        with open(RUN_STATE, "r", encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    return st if st.get("date") == _today() and st.get("status") in DONE_STATUSES else None


def _record_run(status, title=""):
    try:
        with open(RUN_STATE, "w", encoding="utf-8") as f:
            json.dump({"date": _today(), "status": status, "title": title,
                       "at": datetime.now().isoformat(timespec="seconds")},
                      f, ensure_ascii=False, indent=1)
    except OSError as e:
        log(f"실행 기록 저장 실패: {e}")


def _notify(text):
    """카카오톡 알림. 실패해도 발행 흐름에는 영향 없다."""
    try:
        from kakao_notify import notify
        notify(text, "https://www.instagram.com/smu.safety")
    except Exception as e:
        log(f"카톡 알림 건너뜀: {type(e).__name__}")


def _make_reel_cover(data):
    """릴 커버 = 1번 표지 카드를 9:16 남색 바탕 가운데에 놓은 그림. 커버를 안 주면 인스타가 영상 중간 프레임을
    골라 피드·프로필 격자에서 제목이 안 보였다(2026-11-06 사용자 지시). 프로필 격자는 가운데 3:4 를 쓰므로
    4:5 카드는 통째로 보인다. 실패해도 게시는 그대로(커버 없이)."""
    try:
        from PIL import Image
        imgs = data.get("images") or []
        if not imgs or not os.path.exists(imgs[0]):
            return None
        card = Image.open(imgs[0]).convert("RGB")
        W, H = 1080, 1920
        card = card.resize((W, int(card.height * W / card.width)))
        bg = Image.new("RGB", (W, H), (11, 21, 46))
        bg.paste(card, (0, (H - card.height) // 2))
        out = os.path.splitext(imgs[0])[0] + "_reel_cover.jpg"
        bg.save(out, "JPEG", quality=92)
        data["cover"] = out
        log(f"릴 커버 준비: {os.path.basename(out)}")
        return out
    except Exception as e:  # noqa: BLE001
        log(f"릴 커버 건너뜀: {type(e).__name__}: {e}")
        return None


def main():
    log("===== 주간 인스타 카드뉴스 시작 =====")
    done = _already_posted_today()
    if done:
        log(f"===== 건너뜀: 오늘({done['date']}) 이미 게시됨({done['status']}, {done.get('title','')}) =====")
        return
    try:
        cfg = load_config()
        data = generate()           # 1) 뉴스 → 카드 문구
        _make_cards(data)           # 2) 카드 PNG 생성(data['images'] 채워짐)

        # 3) 게시: reel.enabled 면 배경음악 릴, 아니면 이미지 캐러셀
        ig = cfg.get("instagram", {})
        emailing = ig.get("paused") and ig.get("email_to")   # 2026-11-24: 게시하지 않고 조교에게 메일 → 조교가 @smu.safety 에 올림
        if cfg.get("reel", {}).get("enabled"):
            from make_reel import make_reel
            make_reel(data)                              # 카드+음악 → 세로 영상
            _make_reel_cover(data)                       # 표지 카드로 릴 커버(2026-11-06 '썸네일이 잘 보이게')
            if not emailing:
                result = post_reel(data, dry_run=False)  # 릴 게시
        elif not emailing:
            result = post_carousel(data, dry_run=False)  # 캐러셀 게시
        if emailing:
            from email_delivery import deliver
            result = deliver(data, cfg)
        log(f"===== 종료: {result.get('status')} (카드 {result.get('images')}장) =====")
        _record_run(result.get("status"), data.get("title", ""))
        fmt = "릴" if cfg.get("reel", {}).get("enabled") else "카드뉴스"
        how = f"메일 발송 → {', '.join(result.get('to') or [])}" if emailing else f"상태: {result.get('status')}"
        _notify(f"[SMUDS 발행완료] 인스타 {fmt}\n{data.get('title','재난안전 카드뉴스')}\n{how}")
    except Exception as e:
        log(f"===== 실패: {e} =====")
        _notify(f"[SMUDS 발행실패] 인스타 주간 카드뉴스\n{type(e).__name__}: {str(e)[:150]}\n"
                "logs/ 를 확인하세요.")
        raise


if __name__ == "__main__":
    main()
