"""출제기준 변경 글 3편(기상기후·도시계획·산업안전)에 넣을 비교 인포그래픽 7장 — CoDesign(CE.SDK).

  python make_infographics.py            # 7장 모두
  python make_infographics.py p1 p4      # 일부만
시스템 파이썬으로 실행(mcp 패키지 필요). 결과: 이 폴더의 <name>.png, 수정 가능한 원본은 CoDesign revision(state.json).
"""
import asyncio, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
IG = r"E:\MacMini\devAPP\AutoSNS\dept\insta-cardnews"
sys.path.insert(0, IG)
os.chdir(IG)
from common import load_config  # noqa: E402
from render_cards_local import DEFAULT_FONT_DIR  # noqa: E402
import render_cards_codesign as RC  # noqa: E402

SRC_LAW = "출처: 큐넷 공지 「2027년부터 변경되는 자격종목 안내」(2026.10.08.) 첨부 법령개정사항"
SRC_CITY = "출처: 큐넷 공지 「2027년 도시계획기사 출제기준 변경에 따른 시험 안내」(2026.10.06.)"
SRC_MET = "출처: 큐넷 공지 「기상기후기사 출제기준 변경 안내」(2026.10.08.), 「2027년부터 변경되는 자격종목 안내」 첨부"
BEFORE, AFTER = "2026.12.31.까지", "2027.1.1.부터"
SAFE = ["산업재해 예방 및 안전보건교육", "인간공학 및 위험성 평가·관리"]

PAGES = [
    dict(name="p1_safety", chip="2027 출제기준 변경 | 산업안전기사", title="산업안전기사 필기\n6과목에서 5과목으로",
         sub="전기설비와 화학설비 안전관리가 한 과목으로 합쳐집니다.", lhead=BEFORE, rhead=AFTER,
         left=SAFE + ["기계·기구 및 설비 안전 관리", "전기설비 안전관리", "화학설비 안전관리", "건설공사 안전관리"],
         right=SAFE + ["기계·기구 및 설비 안전 관리", "전기 및 화학설비 안전관리", "건설공사 안전관리"],
         map=[0, 1, 2, 3, 3, 4], hl=[3],
         facts=[["적용", "2027.1.1.부터"], ["근거", "국가기술자격법 시행규칙 개정(고용노동부령 제483호, 2026.9.7.)"],
                ["실기", "공지 자료에 변경 내용이 없습니다"]], source=SRC_LAW),
    dict(name="p2_safety_ind", chip="2027 출제기준 변경 | 산업안전산업기사", title="산업안전산업기사 필기\n5과목에서 4과목으로",
         sub="기계·기구와 건설공사 안전관리가 한 과목으로 합쳐집니다.", lhead=BEFORE, rhead=AFTER,
         left=SAFE + ["기계·기구 및 설비 안전관리", "전기 및 화학설비 안전관리", "건설공사 안전관리"],
         right=SAFE + ["기계·기구 및 건설공사 안전관리", "전기 및 화학설비 안전관리"],
         map=[0, 1, 2, 3, 2], hl=[2], align="top",
         facts=[["적용", "2027.1.1.부터"],
                ["과목 면제", "산업안전산업기사와 건설안전산업기사 사이의 건설공사 안전관리 과목 면제가 끝납니다"]],
         source=SRC_LAW),
    dict(name="p3_bangjae", chip="2027 출제기준 변경 | 방재기사", title="방재기사 필기\n5과목에서 4과목으로",
         sub="방재사업 과목이 빠집니다.", lhead=BEFORE, rhead=AFTER,
         left=["재난관리", "방재시설", "재해분석", "재해대책", "방재사업"],
         right=["재난관리", "방재시설", "재해분석", "재해대책"], map=[0, 1, 2, 3, -1], hl=[],
         facts=[["적용", "2027.1.1.부터"], ["2027년 시험", "정기 기사 2회와 3회에만 시행(1회 없음)"]], source=SRC_LAW),
    dict(name="p4_city_written", chip="2027 출제기준 변경 | 도시계획기사", title="도시계획기사 필기\n5과목에서 4과목으로",
         sub="도시계획론과 국토 및 지역계획이 한 과목으로 합쳐집니다.", lhead=BEFORE, rhead=AFTER,
         left=["도시계획론", "도시설계 및 단지계획", "도시개발론", "국토 및 지역계획", "도시계획 관계 법규"],
         right=["도시 및 지역계획", "지구단위계획", "도시개발계획", "도시계획 관계 법규"],
         map=[0, 1, 2, 0, 3], hl=[0], align="top",
         facts=[["문항과 시간", "100문제 2시간 30분에서 80문제 2시간으로"], ["적용", "2027년 정기 기사 제1회 필기부터"],
                ["합격 기준", "과목별 40점 이상, 평균 60점 이상(변경 없음)"]], source=SRC_CITY),
    dict(name="p5_city_practical", chip="2027 출제기준 변경 | 도시계획기사", title="도시계획기사 실기\n도면작성 한 과제로",
         sub="인구추정 등 주관식 작업형 과제가 빠집니다.", lhead=BEFORE, rhead=AFTER,
         left=["제1과제 인구추정 등 주관식 작업형(40점)", "제2과제 도면작성(60점)"],
         right=["도면작성(100점)"], map=[-1, 0], hl=[0],
         facts=[["시험시간", "4시간에서 3시간으로"], ["적용", "2027년 정기 기사 제1회 실기부터"],
                ["작업 방법", "핸드프리 제도 그대로, CAD 전환은 정해진 바 없음"]], source=SRC_CITY),
    dict(name="p6_met_written", chip="2027 출제기준 변경 | 기상기후기사", title="기상기후기사 필기\n5과목에서 4과목으로",
         sub="기상기사에서 종목 이름이 바뀌고 과목이 새로 짜였습니다.",
         lhead="기상기사(" + BEFORE + ")", rhead="기상기후기사(" + AFTER + ")",
         left=["기상관측법", "대기물리학", "대기운동학", "기후학", "일기분석 및 예보론"],
         right=["대기관측 및 예보", "대기 운동", "대기 물리", "기후 및 기후 변화"], map=None, hl=[],
         facts=[["문항과 시간", "객관식 80문제, 2시간(과목당 20문제)"], ["적용 기간", "2027.1.1.부터 2031.12.31.까지"]],
         source=SRC_MET),
    dict(name="p7_met_practical", chip="2027 출제기준 변경 | 기상기후기사", title="기상기후기사 실기\n과목 이름이 바뀝니다",
         sub="작업형으로 치르며 기후예측이 과목명에 들어갑니다.",
         lhead="기상기사(" + BEFORE + ")", rhead="기상기후기사(" + AFTER + ")",
         left=["일기분석 및 예보 실무"], right=["기상예보 및 기후예측 실무"], map=[0], hl=[0],
         facts=[["검정 방법", "작업형, 약 4시간"], ["주요 항목", "종관예보, 수치예보, 기후변화현상파악"]], source=SRC_MET),
]

PRE, KOP = RC.PRE_FILE, RC.KOP_FILE


def _wrap(s, font, size, width, fd):
    return RC.LS.join(RC.wrap(p, os.path.join(fd, font), size, width).replace("\n", RC.LS) for p in s.split("\n"))


def layout(p, fd):
    q = dict(p)
    q["title"] = _wrap(p["title"], PRE, 58, 920, fd)
    q["sub"] = _wrap(p["sub"], KOP, 30, 920, fd)
    for side in ("left", "right"):
        q[side] = [_wrap(s, KOP, 28, 344, fd) for s in p[side]]
    q["facts"] = [[a, _wrap(b, KOP, 26, 700, fd)] for a, b in p["facts"]]
    q["source"] = _wrap(p["source"], KOP, 21, 700, fd)
    return q


async def run(names):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    fd = (load_config().get("local_render", {}) or {}).get("font_dir") or DEFAULT_FONT_DIR
    if os.name == "nt":
        RC.patch_npx_cache()
    params = StdioServerParameters(command="npx.cmd" if os.name == "nt" else "npx", args=["-y", RC.PKG, "stdio"],
                                   env={**os.environ, "IMGLY_DIAGNOSTICS_FILE": "false"})
    src = open(os.path.join(HERE, "compare.js"), encoding="utf-8").read()
    st_path = os.path.join(HERE, "state.json")
    st = json.load(open(st_path, encoding="utf-8")) if os.path.exists(st_path) else {}
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            add = lambda p: RC._call(s, "asset_add", {"source": {"path": p}})
            fonts = {"pre": json.loads(await add(os.path.join(fd, PRE)))["uri"],
                     "kop": json.loads(await add(os.path.join(fd, KOP)))["uri"]}
            logo = RC._white_logo(HERE)
            logo_uri = json.loads(await add(logo))["uri"] if logo else ""
            parent = None
            for p in PAGES:
                if names and not any(p["name"].startswith(n) for n in names):
                    continue
                D = {"fonts": fonts, "logo": logo_uri, "P": layout(p, fd)}
                args = {"parent": parent, "code": f"const D = {json.dumps(D, ensure_ascii=False)};\n" + src,
                        "render": False, "note": f"출제기준 비교 인포그래픽 {p['name']}"}
                if parent is None:
                    args["title"] = "출제기준 변경 비교 인포그래픽 2027"
                t = await RC._call(s, "edit", args)
                parent = json.loads(t.split("\n", 1)[0])["revision"]
                res = json.loads(re.search(r"PAGE (\{.*?\})", t).group(1))
                out = os.path.join(HERE, p["name"] + ".png")
                await RC._call(s, "export", {"format": "png", "revision": parent, "blockId": res["page"], "outPath": out})
                print(p["name"], "넘침" if res["over"] else "ok", res["bottom"], out, flush=True)
            st["revision"] = parent
            json.dump(st, open(st_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("revision", parent)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1:]))
