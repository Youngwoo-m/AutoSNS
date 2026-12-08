"""숏츠 나레이션을 만든다 — 숏츠 제작 공용 도구(shorts-maker 에이전트·클로드 작업).

음성 엔진 두 가지(2026-10-22 edge 로 바꿨다가 2026-10-28 사용자 지시로 기본을 Voicebox 로 되돌렸다):
  edge       edge-tts 'ko-KR-InJoonNeural'. 인터넷만 있으면 몇 초, 맥 부하 없음. 시드·받아 적기 검사 없음.
  voicebox   Voicebox 내 목소리 1샘플(기본, 2026-10-28 복귀). 과부하 시 DEFAULT_BACKEND 를 "edge" 로 바꾸거나
             `--backend edge` / 환경변수 SHORTS_VOICE_BACKEND=edge 로 쓴다. 평소 꺼 두므로 이 도구가
             `shared/voicebox.sh up/down <작업>` 으로 켜고(응답할 때까지 기다림) 끝나면 끈다(--keep 이면 안 끔).

    python shorts_voice.py --text-file 대본.txt --out voice.wav [--backend edge|voicebox] [--seed 14005] [--check] [--job survey-daily]

  --check   (voicebox 만) 만든 음성을 Voicebox 의 음성 인식(/transcribe)으로 다시 받아 적어 대본과 비교한다
            (고유명사·'곱하기'·'제곱' 같은 낱말이 잘못 읽혔는지 보는 용도. 인식기 오류일 수도 있으니 참고만).
결과는 마지막 줄 JSON: {"status": "ok"|"error", "out", "seconds", "backend", "voice", "voice_label", "seed", "generation_id", "check": {...}, "message"}
`voice_label` 은 화면 고지·설명에 그대로 넣는 음성 고지 문구다(edge: 'AI 합성 음성(TTS)', voicebox: 'AI 합성 음성(본인 목소리 복제)').
voicebox 에서는 같은 대본이라도 --seed 를 바꾸면 억양이 달라진다. 길이가 20초를 넘으면 대본을 줄여야 한다(빠르게 읽히게 하지 않는다).
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
VB = "http://127.0.0.1:17493/"
# 내 목소리(강의 8샘플, E:\MacMini\voice\samples_lecture_20261106). 2026-11-06 사용자 선택 — 1샘플 6be74d1d·Mac 옛 9ae4198e 대신
PROFILE = os.environ.get("VOICEBOX_PROFILE", "0918a877-1b62-440c-82e2-7a06dc4aae33")
SH = os.path.join(ROOT, "shared", "voicebox.sh")
# Windows(2026-11-06): voicebox.sh 대신 common/shared/voicebox_win.py 로 켜고 끈다
VB_CTL = ([sys.executable, os.path.join(ROOT, "common", "shared", "voicebox_win.py")] if sys.platform == "win32"
          else ["bash", SH])

# 기본 음성 엔진. 2026-10-28 사용자 지시로 Voicebox 로 되돌렸다. 맥이 과부하되면 이 한 줄을 "edge" 로 바꾼다.
DEFAULT_BACKEND = "voicebox"
EDGE_VOICE = "ko-KR-InJoonNeural"
EDGE_RATE = "+10%"   # +0% 는 Voicebox 보다 느려 같은 대본이 25초(공백 제외 108자)였다 — +10% 는 약 23초
VOICE_LABEL = {"edge": "AI 합성 음성(TTS)", "voicebox": "AI 합성 음성(본인 목소리 복제)"}


def out(status, **kw):
    print(json.dumps({"status": status, **kw}, ensure_ascii=False))
    return 0 if status == "ok" else 1


def _json(req, timeout=120):
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def seconds_of(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return round(float(p.stdout.strip()), 3)
    except ValueError:
        return None


def edge_generate(text, out_wav, voice=EDGE_VOICE, rate=EDGE_RATE):
    """edge-tts 로 mp3 를 받아 wav 로 바꿔 저장한다(Voicebox 결과와 같은 wav 형식)."""
    import edge_tts

    async def _run(path):
        kw = {"voice": voice}
        if rate and rate != "+0%":
            kw["rate"] = rate
        await edge_tts.Communicate(text, **kw).save(path)

    with tempfile.TemporaryDirectory() as d:
        mp3 = os.path.join(d, "v.mp3")
        asyncio.run(_run(mp3))
        if not os.path.isfile(mp3) or os.path.getsize(mp3) < 1000:
            raise RuntimeError("edge-tts 가 음성을 만들지 못했습니다(인터넷 연결 확인)")
        os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ar", "44100", "-ac", "1", out_wav],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("wav 변환 실패: " + r.stderr.strip()[-200:])


class Stuck(RuntimeError):
    """음성 하나가 대기 한도 안에 끝나지 않음(모델이 끝을 못 맺고 계속 만드는 경우 — 2026-11-08 13:24 실제로 10분 멈춤)."""


def wait_limit(text):
    """대기 한도(초): 20초 + 글자당 1초, 최대 2분. RTX 3080 Ti 실측은 문장 하나 12~20초(2026-11-08)."""
    return min(120, 20 + len(text))


def generate(text, seed):
    body = dict(profile_id=PROFILE, text=text, language="ko", engine="qwen", model_size="0.6B",
                seed=seed, normalize=True, max_chunk_chars=250)
    g = _json(urllib.request.Request(VB + "generate", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}))
    t0 = time.time()
    while g.get("status") != "completed":
        if g.get("status") in ("failed", "cancelled"):
            raise RuntimeError("음성 합성 실패: " + json.dumps(g, ensure_ascii=False)[:300])
        if time.time() - t0 > wait_limit(text):
            raise Stuck(f"음성 합성 {wait_limit(text)}초 초과(멈춤)")
        time.sleep(3)
        g = _json(urllib.request.Request(VB + "history/" + g["id"]), 40)
    return g


def _voicebox_lock(job):
    """음성을 만드는 동안만 'voicebox' 자원을 잡는다(2026-11-08) — 작업 전체가 아니라 생성 구간만이라 긴 작업끼리 오래 막지 않는다.
    잠금 도구를 못 읽으면 잠금 없이 진행한다(음성 생성을 막지 않게)."""
    import contextlib
    try:
        sys.path.insert(0, ROOT)
        from shared.axlock import hold
        return hold(["voicebox"], job=f"voice:{job}", wait=900, check_stop=False)
    except Exception:  # noqa: BLE001
        return contextlib.nullcontext()


def free_gpu():
    """음성 합성 전에 같은 GPU(12GB)를 쓰는 ComfyUI·Ollama 모델을 내린다(2026-11-24).
    그날 FLUX(ComfyUI)·Ollama 9B 가 메모리를 잡은 채라 Voicebox 가 시드 3개 모두 멈췄다.
    ComfyUI /free 는 진행 중인 작업이 끝난 뒤 내리고, Ollama keep_alive 0 도 요청이 끝난 뒤 내린다. 실패해도 넘어간다."""
    done = []
    try:
        urllib.request.urlopen(urllib.request.Request(
            "http://127.0.0.1:8188/free", data=b'{"unload_models": true, "free_memory": true}',
            headers={"Content-Type": "application/json"}), timeout=10).read()
        done.append("comfyui")
    except OSError:
        pass
    try:
        ps = json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=5).read())
        for m in ps.get("models", []):
            urllib.request.urlopen(urllib.request.Request(
                "http://127.0.0.1:11434/api/generate", data=json.dumps({"model": m["name"], "keep_alive": 0}).encode(),
                headers={"Content-Type": "application/json"}), timeout=30).read()
            done.append("ollama:" + m["name"])
    except (OSError, ValueError, KeyError):
        pass
    if done:
        time.sleep(3)
        print("GPU 비움: " + ", ".join(done), file=sys.stderr)
    return done


def generate_safely(text, seed, job):
    """멈추거나 실패하면 Voicebox 를 다시 켜고 다른 시드로 다시(최대 3번, 2026-11-08). 모두 실패하면 예외를 올린다.
    잠금을 잡은 채 다시 켜므로 다른 작업의 생성을 끊지 않는다(그 작업은 잠금을 기다리는 중)."""
    # 2026-11-08 실측: 같은 문장도 시드에 따라 멈추거나(문장 A) 두 시드 모두 멈춘다(문장 B) → 다른 시드로 최대 2번 더
    with _voicebox_lock(job):
        free_gpu()
        fails = []
        for k in range(3):
            if k:
                r = subprocess.run([*VB_CTL, "restart", job], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
                if r.returncode != 0:
                    raise RuntimeError(f"{fails} → Voicebox 다시 켜기 실패: {(r.stdout or r.stderr).strip()[-150:]}")
            try:
                return generate(text, seed + k), seed + k, ("; ".join(fails) or None)
            except (Stuck, RuntimeError, OSError) as e:
                fails.append(f"시드 {seed + k}: {type(e).__name__}: {str(e)[:80]}")
        raise Stuck(" / ".join(fails))


def transcribe(path):
    """Voicebox /transcribe(multipart)로 받아 적는다."""
    boundary = "----ax" + uuid.uuid4().hex
    data = open(path, "rb").read()
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\nko\r\n".encode(),
             f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{os.path.basename(path)}\"\r\n"
             "Content-Type: audio/wav\r\n\r\n".encode(), data, f"\r\n--{boundary}--\r\n".encode()]
    req = urllib.request.Request(VB + "transcribe", data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return _json(req, 300)


def main():
    ap = argparse.ArgumentParser(description="숏츠 나레이션(Voicebox 내 목소리 기본 / edge-tts)")
    ap.add_argument("--backend", choices=["edge", "voicebox"],
                    default=os.environ.get("SHORTS_VOICE_BACKEND", DEFAULT_BACKEND))
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--out", required=True, help="저장할 wav 경로")
    ap.add_argument("--seed", type=int, default=14005, help="(voicebox 만)")
    ap.add_argument("--voice", default=EDGE_VOICE, help="(edge 만) edge-tts 음성 이름")
    ap.add_argument("--rate", default=EDGE_RATE, help="(edge 만) 속도, 예 +0%% / +6%%")
    ap.add_argument("--check", action="store_true", help="(voicebox 만) 받아 적기 검사")
    ap.add_argument("--job", default="shorts-voice", help="Voicebox 사용 표시 이름")
    ap.add_argument("--keep", action="store_true", help="끝나도 Voicebox 를 끄지 않는다")
    a = ap.parse_args()
    text = " ".join(open(a.text_file, encoding="utf-8").read().split())
    if not text:
        return out("error", message="대본이 비어 있습니다")
    try:   # 119 → '일일구', 112 → '일일이'(2026-11-10 사용자 지정 — TTS 가 '백십구'로 읽음)
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from shared.tts_read import spoken
        text = spoken(text)
    except Exception:  # noqa: BLE001
        pass
    # Voicebox 는 밤 10시~새벽 6시에만 쓴다(2026-12-08 사용자 지정, common/shared/voicebox_hours.py). 그 밖이면 edge 로 넘어간다.
    if a.backend == "voicebox":
        sys.path.insert(0, os.path.join(ROOT, "common", "shared"))
        from voicebox_hours import in_window, window_text
        if not in_window():
            print(f"Voicebox 는 {window_text()} 에만 씁니다 → edge-tts 로 만듭니다", file=sys.stderr)
            a.backend = "edge"
    if a.backend == "edge":
        try:
            edge_generate(text, a.out, a.voice, a.rate)
            sec = seconds_of(a.out)
            res = {"out": os.path.abspath(a.out), "seconds": sec, "backend": "edge", "voice": a.voice,
                   "voice_label": VOICE_LABEL["edge"]}
            if a.check:
                res["check"] = {"note": "edge-tts 는 받아 적기 검사를 하지 않는다(숫자·고유명사는 화면 자막과 대본 표기를 직접 확인)."}
            if sec and sec > 20.0:
                return out("error", message=f"음성이 {sec}초로 20초를 넘습니다 — 대본을 줄이세요", **res)
            return out("ok", **res)
        except Exception as e:
            return out("error", message=f"{type(e).__name__}: {str(e)[:300]}")
    started = subprocess.run([*VB_CTL, "up", a.job], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    if started.returncode == 2:     # 켜는 사이 사용 시간(밤 10시~새벽 6시)이 끝났다 — edge 로 다시
        return subprocess.call([sys.executable, os.path.abspath(__file__), *sys.argv[1:], "--backend", "edge"])
    if started.returncode != 0:
        return out("error", message="Voicebox 를 켜지 못했습니다: " + (started.stderr or started.stdout).strip()[-200:])
    try:
        g, seed, retried = generate_safely(text, a.seed, a.job)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "wb") as f:
            f.write(urllib.request.urlopen(VB + "audio/" + g["id"], timeout=120).read())
        sec = seconds_of(a.out)
        res = {"out": os.path.abspath(a.out), "seconds": sec, "backend": "voicebox", "voice_label": VOICE_LABEL["voicebox"],
               "seed": seed, "generation_id": g["id"]}
        if retried:
            res["retried"] = retried
        if a.check:
            t = transcribe(a.out)
            res["check"] = {"heard": (t.get("text") or "").strip(), "script": text,
                            "note": "인식기가 잘못 받아 적었을 수도 있다 — 다른 낱말로 읽혔다면 대본의 표기(한글 풀어쓰기)를 바꿔 seed 를 달리해 다시"}
        if sec and sec > 20.0:
            return out("error", message=f"음성이 {sec}초로 20초를 넘습니다 — 대본을 줄이세요", **res)
        return out("ok", **res)
    except Exception as e:
        return out("error", message=f"{type(e).__name__}: {str(e)[:300]}")
    finally:
        if not a.keep:
            subprocess.run([*VB_CTL, "down", a.job], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


if __name__ == "__main__":
    sys.exit(main())
