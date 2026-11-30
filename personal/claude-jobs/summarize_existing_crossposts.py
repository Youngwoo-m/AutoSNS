"""이미 올린 개인 Blogger(geoaina) 교차 글을 '요약 + 티스토리 원문 링크'로 바꾼다(2026-11-30 사용자 지정).

사용자: "티스토리를 원본으로 놓고, 네이버, 블로거를 요약으로 넣겠습니다. 기존 글도 수정해주세요."
짝 찾기: ① 작업 기록 state/*.jsonl 의 urls.tistory ↔ urls.blogger ② 본문 끝 '티스토리에 먼저 올린 글' 원문 링크
③ 같은 제목. 티스토리 짝이 없는 글(GeoAI 시리즈 등 블로거가 원본인 글)은 건드리지 않는다.
고치기 전에 글 JSON 전체를 backups/crosspost_summary_20261130/blogger/<글ID>.json 에 남긴다(되돌리기: --restore).
제목·라벨·주소·발행일은 그대로 두고 본문(content)만 바꾼다. 이미 요약된 글은 건너뛴다.

    python summarize_existing_crossposts.py --dry [--limit 3]      # 바꿀 글 목록과 요약 미리보기만
    python summarize_existing_crossposts.py --go [--limit N]
    python summarize_existing_crossposts.py --restore 글ID          # 백업 본문으로 되돌림
"""
import argparse
import datetime
import glob
import html
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dept/naver-blog-auto"))
HERE = Path(__file__).resolve().parent
BACKUP = ROOT / "backups/crosspost_summary_20261130/blogger"
LOG = HERE / "state/crosspost_summary_blogger.jsonl"
FOOTER = re.compile(r'티스토리에 먼저 올린 글입니다\.\s*원문:\s*<a href="(https://na-geoai\.tistory\.com/\d+)"')


def norm(t):
    return re.sub(r"\s+", " ", html.unescape(t or "")).strip()


def state_pairs():
    by_blogger, by_title = {}, {}
    for f in glob.glob(str(HERE / "state/*.jsonl")):
        for line in open(f, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            u = r.get("urls") or {}
            t = str(u.get("tistory") or "")
            if "na-geoai.tistory.com" not in t:
                continue
            if str(u.get("blogger") or "").startswith("http"):
                by_blogger[u["blogger"].split("?")[0]] = t
            if r.get("title"):
                by_title[norm(r["title"])] = t
    return by_blogger, by_title


def all_posts(gb):
    svc, bid = gb.service(), gb.blog_id()
    items, token = [], None
    while True:
        d = svc.posts().list(blogId=bid, status=["LIVE"], fetchBodies=True, maxResults=50, pageToken=token,
                             fields="items(id,title,url,content,labels,published,updated),nextPageToken").execute()
        items += d.get("items", [])
        token = d.get("nextPageToken")
        if not token:
            return svc, bid, items


def log(rec):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    rec["at"] = datetime.datetime.now().isoformat(timespec="seconds")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry", action="store_true")
    g.add_argument("--go", action="store_true")
    g.add_argument("--restore", metavar="POST_ID")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--preview", default="", help="--dry 때 첫 요약 HTML 을 저장할 경로")
    a = ap.parse_args()

    import geoai_blogger as gb
    from shared.crosspost_summary import MARK, summarize, text_of
    if a.restore:
        rec = json.loads((BACKUP / f"{a.restore}.json").read_text(encoding="utf-8"))
        gb.service().posts().patch(blogId=gb.blog_id(), postId=a.restore, body={"content": rec["content"]}).execute()
        log({"id": a.restore, "status": "restored", "url": rec.get("url")})
        print(json.dumps({"status": "restored", "url": rec.get("url")}, ensure_ascii=False))
        return 0

    by_blogger, by_title = state_pairs()
    svc, bid, posts = all_posts(gb)
    todo, already = [], 0
    for p in posts:
        body = p.get("content") or ""
        if MARK in body:
            already += 1
            continue
        url = p["url"].split("?")[0]
        m = FOOTER.search(body)
        src = by_blogger.get(url) or (m.group(1) if m else "") or by_title.get(norm(p["title"]), "")
        if src:
            todo.append((p, src))
    print(f"블로거 글 {len(posts)}편 중 티스토리 짝 {len(todo) + already}편(이미 요약 {already}편), 바꿀 글 {len(todo)}편",
          file=sys.stderr)
    if a.limit:
        todo = todo[:a.limit]
    from shared.axlock import stopped
    done = fail = 0
    for p, src in todo:
        try:
            new = summarize(p["content"], src, keep_coupang=True)
        except Exception as e:
            fail += 1
            log({"id": p["id"], "url": p["url"], "tistory": src, "status": "error", "message": str(e)[:200]})
            print(f"  실패 {p['url']}: {e}", file=sys.stderr)
            continue
        before, after = len(text_of(p["content"])), len(text_of(new))
        if a.dry:
            print(f"  {p['url']} ← {src} | {before}→{after}자 | {p['title'][:50]}", file=sys.stderr)
            if a.preview and not done:
                Path(a.preview).write_text(new, encoding="utf-8")
            done += 1
            continue
        if stopped():
            print("비상 정지 — 멈춥니다", file=sys.stderr)
            break
        BACKUP.mkdir(parents=True, exist_ok=True)
        bk = BACKUP / f"{p['id']}.json"
        if not bk.exists():
            bk.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            svc.posts().patch(blogId=bid, postId=p["id"], body={"content": new}).execute()
            done += 1
            log({"id": p["id"], "url": p["url"], "tistory": src, "status": "summarized", "chars": [before, after]})
        except Exception as e:
            fail += 1
            log({"id": p["id"], "url": p["url"], "tistory": src, "status": "error", "message": str(e)[:200]})
            print(f"  실패 {p['url']}: {e}", file=sys.stderr)
        time.sleep(1.5)
    print(json.dumps({"status": "dry" if a.dry else "done", "changed": done, "failed": fail,
                      "already": already}, ensure_ascii=False))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
