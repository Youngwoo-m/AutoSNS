"""이미 올린 개인 네이버(safeworking) 교차 글을 '요약 + 티스토리 원문 링크'로 바꾼다(2026-11-30 사용자 지정).

사용자: "티스토리를 원본으로 놓고, 네이버, 블로거를 요약으로 넣겠습니다. 기존 글도 수정해주세요."
짝은 작업 기록 state/*.jsonl 의 urls.tistory ↔ urls.naver. 글마다 naver_renew_personal.py --go 를 부른다
(수정 화면에서 본문만 지우고 요약을 붙여 다시 발행 — 제목·카테고리·태그·주소는 그대로, profile:safeworking 잠금).
결과는 state/crosspost_summary_naver.jsonl 에 남기고, renewed 로 끝난 글은 다시 하지 않는다.
네이버 글 수정은 이전 본문을 따로 보관하지 않는다 — 원문은 티스토리에 그대로 있다.

    python renew_naver_summaries.py --plan            # 남은 짝 목록
    python renew_naver_summaries.py --go [--limit N]
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LEAF = ROOT / "dept/naver-blog-auto"
PY = LEAF / ".venv/Scripts/python.exe" if os.name == "nt" else LEAF / ".venv/bin/python"
LOG = HERE / "state/crosspost_summary_naver.jsonl"


def pairs():
    out = {}
    for f in sorted(glob.glob(str(HERE / "state/*.jsonl"))):
        if "crosspost_summary" in f:
            continue
        for line in open(f, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            u = r.get("urls") or {}
            t, n = str(u.get("tistory") or ""), str(u.get("naver") or "")
            m = re.search(r"(?:safeworking/|logNo=)(\d{9,})", n)
            if "na-geoai.tistory.com" in t and m:
                out[m.group(1)] = {"tistory": t.rstrip("/"), "title": r.get("title", ""),
                                   "job": Path(f).stem}
    return out


def done():
    s = set()
    if LOG.exists():
        for line in open(LOG, encoding="utf-8"):
            r = json.loads(line)
            if r.get("status") == "renewed":
                s.add(r["log_no"])
    return s


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--plan", action="store_true")
    g.add_argument("--go", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    todo = [(k, v) for k, v in pairs().items() if k not in done()]
    print(f"남은 네이버 글 {len(todo)}편", file=sys.stderr)
    if a.plan:
        for k, v in todo:
            print(k, v["tistory"], v["title"][:50])
        return 0
    if a.limit:
        todo = todo[:a.limit]
    ok = bad = 0
    # PYTHONUTF8: 윈도 기본 cp949 로 줄표(—)를 못 써 실패한 적이 있다(2026-11-30, 11-09·11-10 티스토리 발행도 같은 오류)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    for k, v in todo:
        res = {}
        for attempt in (1, 2):
            p = subprocess.run([str(PY), "naver_renew_personal.py", "--log-no", k, "--tistory-url", v["tistory"],
                                "--go", "--job", "crosspost-summary"], cwd=LEAF, env=env,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
            lines = [x for x in p.stdout.strip().splitlines() if x.startswith("{")]
            res = json.loads(lines[-1]) if lines else {"status": "error", "message": p.stderr[-300:]}
            if res.get("status") == "renewed" or "no such window" not in str(res.get("message", "")).lower():
                break
            time.sleep(10)
        rec = {"log_no": k, "tistory": v["tistory"], "job": v["job"], "status": res.get("status"),
               "message": str(res.get("message", ""))[:200], "at": datetime.datetime.now().isoformat(timespec="seconds")}
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if res.get("status") == "renewed":
            ok += 1
        else:
            bad += 1
            print(f"  실패 {k}: {rec['message'][:120]}", file=sys.stderr)
            if "비상 정지" in rec["message"] or "로그인" in rec["message"]:
                break
        time.sleep(5)
    print(json.dumps({"renewed": ok, "failed": bad}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
