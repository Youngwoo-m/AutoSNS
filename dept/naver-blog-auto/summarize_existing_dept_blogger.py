"""학과 Blogger(smuds2026)에 전문 복사된 학과 네이버(studs23) 글을 '요약 + 네이버 원문 링크'로 바꾼다(2026-11-30).

사용자: 티스토리 원본·블로거 요약 결정에 이어 "둘 다 고쳐줘" — 학과 네이버 → 학과 Blogger 전문 복사도 요약으로.
짝: 주간 수집 자료(common/analytics/snapshots/parts/blog.json — 네이버 글 제목·주소)와 블로거 글 제목이 같은 것.
'[요약]' 글(dept-crosspost)과 이미 요약된 글은 건드리지 않는다. 고치기 전 글 JSON 을
backups/crosspost_summary_20261130/dept_blogger/<글ID>.json 에 남긴다(되돌리기: --restore 글ID).

    .venv/Scripts/python.exe summarize_existing_dept_blogger.py --dry | --go [--limit N]
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
BACKUP = os.path.join(ROOT, "backups", "crosspost_summary_20261130", "dept_blogger")
LOG = os.path.join(HERE, "logs", "crosspost_summary_dept_blogger.jsonl")
NAVER = os.path.join(ROOT, "common", "analytics", "snapshots", "parts", "blog.json")


def norm(t):
    return re.sub(r"\s+", "", html.unescape(t or ""))


def log(rec):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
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
    a = ap.parse_args()

    from common import load_config
    import post_blogger as pb
    from googleapiclient.discovery import build
    from shared.crosspost_summary import MARK, summarize, text_of
    from follow_box import follow_box_html
    cfg = load_config()
    bid = str(cfg["blogger"]["blog_id"])
    svc = build("blogger", "v3", credentials=pb._creds(cfg), cache_discovery=False)
    if a.restore:
        rec = json.load(open(os.path.join(BACKUP, f"{a.restore}.json"), encoding="utf-8"))
        svc.posts().patch(blogId=bid, postId=a.restore, body={"content": rec["content"]}).execute()
        log({"id": a.restore, "status": "restored", "url": rec.get("url")})
        print(json.dumps({"status": "restored", "url": rec.get("url")}, ensure_ascii=False))
        return 0

    naver = {norm(x["title"]): x["url"] for x in json.load(open(NAVER, encoding="utf-8"))["items"]
             if x.get("url") and "blog.naver.com" in x["url"]}
    posts, token = [], None
    while True:
        d = svc.posts().list(blogId=bid, status=["LIVE"], fetchBodies=True, maxResults=50, pageToken=token,
                             fields="items(id,title,url,content),nextPageToken").execute()
        posts += d.get("items", [])
        token = d.get("nextPageToken")
        if not token:
            break
    todo, already = [], 0
    for p in posts:
        if p["title"].startswith("[요약]"):
            continue
        if MARK in (p.get("content") or ""):
            already += 1
            continue
        u = naver.get(norm(p["title"]))
        body = p.get("content") or ""
        # 재난 숏츠 소개 글처럼 영상이 들었거나 짧은 글은 요약하면 영상이 빠진다 — 그대로 둔다
        if u and ("<iframe" in body or "youtube.com/embed" in body or len(text_of(body)) < 800):
            continue
        if u:
            todo.append((p, u.split("?")[0]))
    print(f"학과 블로거 글 {len(posts)}편 중 네이버 짝 {len(todo) + already}편(이미 요약 {already}편), 바꿀 글 {len(todo)}편",
          file=sys.stderr)
    if a.limit:
        todo = todo[:a.limit]
    from shared.axlock import stopped
    done = fail = 0
    for p, src in todo:
        try:
            new = summarize(p["content"], src, keep_coupang=False, site_label="네이버 블로그") \
                + "\n" + follow_box_html(cfg, "blogger")
        except Exception as e:
            fail += 1
            print(f"  실패 {p['url']}: {e}", file=sys.stderr)
            if a.go:
                log({"id": p["id"], "url": p["url"], "naver": src, "status": "error", "message": str(e)[:200]})
            continue
        before, after = len(text_of(p["content"])), len(text_of(new))
        if a.dry:
            print(f"  {p['url']} ← {src} | {before}→{after}자 | {p['title'][:50]}", file=sys.stderr)
            done += 1
            continue
        if stopped():
            print("비상 정지 — 멈춥니다", file=sys.stderr)
            break
        os.makedirs(BACKUP, exist_ok=True)
        bk = os.path.join(BACKUP, f"{p['id']}.json")
        if not os.path.exists(bk):
            with open(bk, "w", encoding="utf-8") as f:
                json.dump(p, f, ensure_ascii=False, indent=1)
        try:
            svc.posts().patch(blogId=bid, postId=p["id"], body={"content": new}).execute()
            done += 1
            log({"id": p["id"], "url": p["url"], "naver": src, "status": "summarized", "chars": [before, after]})
        except Exception as e:
            fail += 1
            log({"id": p["id"], "url": p["url"], "naver": src, "status": "error", "message": str(e)[:200]})
            print(f"  실패 {p['url']}: {e}", file=sys.stderr)
        time.sleep(1.5)
    print(json.dumps({"status": "dry" if a.dry else "done", "changed": done, "failed": fail, "already": already},
                     ensure_ascii=False))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
