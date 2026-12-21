# 인스타그램 재난안전 카드뉴스 자동화

재난안전 뉴스(Google News RSS) → Claude로 카드 문구 생성 → **Codesign 디자인**으로
카드(PNG) 생성(실패하면 로컬 렌더러) → 조교 이메일로 발송. 수·토 자동 실행.
(2026-11-24부터 인스타 계정 정지로 직접 게시 대신 `instagram.email_to` 조교 메일로 보낸다.)

기존 `naver-blog-auto` 와 **독립**된 프로젝트입니다(다른 크롬 프로필·스케줄·로그).

## 파이프라인

```
fetch_news.py         재난안전 뉴스 수집 (네이버 프로젝트와 동일 로직, API 키 불필요)
generate_cards.py     Claude API → 카드별 문구 + 캡션 + 해시태그 (사실성 원칙 유지)
render_cards_codesign.py [기본] Codesign(CE.SDK) → 남색·호박색 카드 PNG (codesign_cards.js 가 페이지 틀)
render_cards_local.py  [대체] 로컬 HTML+헤드리스Chrome → KoPubWorld 카드 PNG (Codesign 실패 시 자동)
gamma_make.py         [쓰지 않음] Gamma REST API (2026-11-30 사용자 지시로 Gamma 디자인 중단)
email_delivery.py     카드 PNG·캡션을 조교 이메일로 발송 (instagram.paused + email_to)
post_instagram.py     Selenium → 인스타 웹 캐러셀 게시 (dry-run 안전장치)
run_weekly.py         위 단계를 묶은 주간 엔트리 (스케줄러가 호출, 실제 게시)
```

### 카드 렌더러 (config `card_renderer`)
- `"codesign"` (기본, 2026-11-30 사용자 지정 「gamma로 디자인하지 않고, codesign으로」):
  `npx @imgly/codesign-mcp@0.4.1` 를 stdio 로 띄워 Claude 없이 카드를 만든다(한 번에 약 13~40초).
  - 디자인: 짙은 남색 `#0E1A2B` 바탕, 호박색 `#F5B841` 강조, 1080×1080. 위쪽 칩(재난안전판 「이번 주 재난안전 소식」,
    토요일 AI판 「이번 주 AI 소식」)·쪽번호, 아래쪽 줄·학과 로고·「넘겨 보기 →」(마지막 장 제외).
  - 장 종류: 표지(날짜·제목 강조·요약), 핵심 포인트(번호 목록), 뉴스(소제목+설명 또는 문단), 마무리(CTA).
  - 글꼴: 제목 Pretendard Bold, 본문 KoPub 돋움 Bold. CE.SDK 는 한글을 단어 중간에서 끊으므로
    줄바꿈은 파이썬이 실제 글꼴 폭으로 계산해 넣는다.
  - 넘치는 장(아래 한계 900px)은 글자를 0.9배씩 줄여 최대 5번 다시 만든다.
  - 제목에 이모지를 넣지 않는다. 그림 안 글자를 AI 가 그리지 않는다(모두 편집 가능한 글자 객체).
  - Windows 에서 npx 캐시의 `resource-route.js` 경로 버그를 실행 전에 자동으로 고친다(원본 `.orig`).
  - 실패하면 로그에 「Codesign 카드 실패 → 로컬 렌더러로」를 남기고 아래 로컬 렌더러로 만든다.
  - 인포그래픽 장·표지 사진은 아직 Codesign 경로에 없다.
  - **디오라마 그림(2026-12-13, `card_images.py`)**: 세명대 게이트웨이 Gemini 이미지로 표지 + 뉴스 카드 최대 2장의 위쪽 띠에
    디오라마 그림을 깐다(16:9 → 표지 420px·뉴스 300px, 아래는 남색 덮개, 그림 위 글자는 흰색, 'AI 생성 그림' 표기).
    먼저 그림 없이 그려 글 끝이 띠(120px 내림)를 넣어도 900px 안에 드는 카드만 고르고, 그래도 넘치면 그림을 뺀다.
    장면 설명은 CLI(주 모형)가 쓰고, 대비·교육·대응 장면만·안전수칙 지키는 인물·간판 글자 없음. 1장 39크레딧(월 할당만, 구매분 안 씀).
    그림은 `cards_<stamp>/_ai_raw_*` 에 남아 다시 렌더할 때 재사용. 실패하면 그림 없는 카드로 그대로 간다.
    켜기: config `"card_images": {"enabled": true}`(기본 꺼짐, `"max"` 3, `"editions"` ["disaster"] — AI판은 "ai" 추가).
    2026-12-21 "카드뉴스 그림 늘리기": 지금 config 는 `"max"` 6, 두 판 모두(회당 최대 약 234크레딧, 글 넘치는 카드는 그대로 빼고 고른다).
    시험: `set AX_CARD_IMAGES=1` 후 `python render_cards_codesign.py posts/<stamp>.json`.
- `"local"` (대체): setup 폴더의 `assets/FONTS/` 에 있는 **KoPubWorld Dotum** 폰트로 직접 렌더.
  단어 중간 줄바꿈·한 글자 위도우를 CSS(word-break:keep-all + text-wrap:pretty)+JS 오토핏으로
  원천 차단. Gamma 크레딧 불필요.
  폰트 경로는 `local_render.font_dir` — **비워두면 `../FONTS` 를 자동으로 찾습니다.**
- `"gamma"`: 쓰지 않는다(2026-11-30). 코드만 남겨 두었다.

## 릴 영상 제작 지침 (2026-10-28 정리)

- **흐름**: `make_reel.py` 가 먼저 Remotion(`remotion_reel.py` → `remotion-shorts/src/insta-reel`)으로 렌더하고, 실패하면 예전 ffmpeg 합성으로 돌아간다. 카드 등장·진행 점·끝 화면·디오라마 편집은 Remotion 이 한다(2026-10-23).
- **입력**: 카드 PNG + 배경음악(`reel.audio_file`, 기본 `assets/bgm.mp3`, 저작권 자유 음원만. 없으면 중단). ffmpeg 폴백은 1080x1920, 카드 가운데·위아래 브랜드색, 카드당 `reel.seconds_per_card`(기본 3.5초).
- **디오라마**(CLAUDE.md 영상 지침): 영상마다 2~3장이 원칙이나 크레딧을 쓰므로 기본은 끈다. `reel.diorama.paths` 에 기존 그림 0~3개를 주면 크레딧을 쓰지 않고, 새로 만들려면 `reel.diorama.scenes`(영어 장면 설명)와 `generate=true` 를 둘 다 켠다. 그림이 들어가면 화면 아래에 AI 생성 그림 고지가 붙는다. 그림 안에 글자 금지, 사고 순간·부상자 같은 고통스러운 장면 금지(대비·대응·구조 장면), 미니어처·틸트시프트 질감을 분명히 한다. 더치 앵글은 대응·구조 장면에만 쓴다.
- **배경 실사**(`reel_broll.py`, 2026-09-29): 카드 위아래 각 490px 띠에만 Pexels → Pixabay 영상을 깐다(카드 940px 은 가리지 않음). 사고·피해 장면은 쓰지 않고 상황 장면(빗길, 숲 연기, 눈길)만 고르며, 카드 아래 띠에 "배경: 자료 화면"을 표기한다. 키가 없거나 받기에 실패하면 단색 배경.
- **글꼴**: 제목·보조 Pretendard Bold, 카드 본문 KoPub 돋움 Bold. 바꿀 때는 `shared/fonts.py` 의 DISPLAY 한 줄만 고친다.

## 최초 1회 설정 (Windows, 2026-11-06부터 Mac 은 쓰지 않음)

1) **의존성 설치** — 공용 파이썬에 설치한다(별도 `.venv` 없음).
   ```
   cd E:\MacMini\devAPP\AutoSNS\dept\insta-cardnews
   python -m pip install -r requirements.txt
   ```
   Codesign 렌더러는 Node(npx)와 파이썬 `mcp` 패키지를 쓴다. 첫 실행 때 npx 가 `@imgly/codesign-mcp@0.4.1` 을 받는다.

2) **설정** — `config.json`(git 에 올리지 않음)
   - `card_renderer`: `"codesign"`
   - `instagram.paused` + `instagram.email_to`: 게시 대신 조교 메일로 보낸다(2026-11-24~).
   - 키 값은 화면·로그·문서에 적지 않는다.

3) **인스타 로그인** — 계정 정지로 지금은 쓰지 않는다. 학과의 새 계정으로 직접 게시를 다시 켤 때만
   `python login_setup_insta.py` 로 학과 크롬 프로필에 로그인한다(비밀번호는 사람이 직접 입력).

## 수동 테스트 (게시·발송 안 함)

```
python generate_cards.py                          # 문구 생성 → posts/<stamp>.json/.txt
python render_cards_codesign.py posts/<stamp>.json # Codesign 카드 → posts/cards_LOCALTEST_CS_<stamp>/
```
`run_weekly.py` 는 시험 실행 옵션이 없어 돌리면 실제로 메일을 보낸다(2026-11-06 시험 실행 게시 사고). 시험할 때는 돌리지 않는다.

## 예약 실행

Windows 작업 스케줄러 `\AutoSNS\dept.instacards.weekly` — 매주 **수·토 08:30**. 수요일은 재난안전판, 토요일은 AI 소식판.
일정은 `dept/run_dept.py` 의 `instacards.weekly` 항목이 정한다. `run_dept.py register --apply` 는 전체 작업을 다시 등록하면서
다른 작업을 꺼 버리므로 쓰지 않고, 이 작업 하나만 켜고 끈다:
```
python ..\run_dept.py disable instacards.weekly
python ..\run_dept.py enable instacards.weekly
```
로그는 `run.out.log`. 같은 날 이미 보냈으면 `run_weekly_state.json` 을 보고 건너뛴다.

## ⚠️ 안전장치 (중요)

- **수동 실행은 게시되지 않습니다.** `post_instagram.py` 를 직접 돌리면 항상 dry-run.
- **실제 게시·발송은 `run_weekly.py`(예약 작업)에서만** 일어납니다.
  (네이버 프로젝트에서 dry_run=false 로 테스트하다 실수 발행했던 사고를 막기 위한 설계)
- 예약 시각에 Windows PC 가 켜져 있어야 합니다.

## 주의

- 인스타그램 웹 자동화는 메타 ToS 상 권장 방식이 아니며 DOM 변경·봇 탐지로 깨질 수 있습니다.
  주 2회 저빈도 + 실제 로그인 프로필로 위험을 낮췄지만, 계정 제재 가능성은 0이 아닙니다.
  더 안정적인 운영이 필요하면 추후 인스타그램 Graph API(비즈니스 계정) 방식으로 전환 가능.
- 비용: Claude(문구) 수 센트. 카드 디자인(Codesign 로컬 엔진)은 크레딧을 쓰지 않는다.
