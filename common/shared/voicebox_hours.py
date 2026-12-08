"""Voicebox 사용 시간 규칙 — 밤 10시부터 새벽 6시까지만(2026-12-08 사용자 지정).

파이프라인은 이 시간 밖에서 Voicebox 서버를 켜지 않는다(켜진 서버도 쓰지 않는다).
시간 밖이면 호출 쪽이 edge-tts 로 넘어간다(shorts_voice.py·disaster-shorts voice.py·tiktok_long.py).
사람이 직접 연 서버·앱은 이 규칙이 닫지 않는다(voicebox_win.py 의 '사람이 연 서버는 끄지 않는다' 원칙 그대로).

기준 시각은 이 PC 의 현지 시각(한국 표준시)이다. 시작 22시는 포함, 끝 06시는 미포함(05:59 까지).
"""
from datetime import datetime

START_HOUR = 22     # 22:00 부터
END_HOUR = 6        # 06:00 직전까지


def in_window(now=None):
    """지금(또는 now)이 Voicebox 를 써도 되는 시간이면 True."""
    h = (now or datetime.now()).hour
    return h >= START_HOUR or h < END_HOUR


def window_text():
    return f"{START_HOUR:02d}:00~{END_HOUR:02d}:00"
