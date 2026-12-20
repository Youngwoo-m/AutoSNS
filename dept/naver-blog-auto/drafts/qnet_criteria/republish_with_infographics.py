"""출제기준 글 3편을 인포그래픽을 넣어 다시 올리고, 방재기사 단독 글을 새로 올린다(2026-12-01 사용자 지정).

  python republish_with_infographics.py            # 원고만 만들어 보여 줌
  python republish_with_infographics.py --go KEY   # KEY: met | city | safety | bangjae
옛 글 삭제는 delete_post.py 로 따로 한다.
"""
import copy, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
NB = os.path.dirname(os.path.dirname(HERE))
IMG = os.path.join(HERE, "infographic")
sys.path.insert(0, NB)
os.chdir(NB)
import qnet_criteria_watch as q  # noqa: E402

LIST10 = "https://www.q-net.or.kr/man004.do?id=man00401&gSite=Q&notiType=10"
LAW = "국가기술자격법 시행규칙 개정에 따라 2027년부터 변경되는 자격종목 안내"
img = lambda n: os.path.join(IMG, n + ".png")


def load(seq):
    return json.load(open(os.path.join(HERE, f"{seq}.json"), encoding="utf-8"))


def tidy_post(p):
    p["intro"] = q.tidy(p["intro"])
    p["summary"] = q.tidy(p["summary"])
    p["faq"] = q.tidy(p["faq"])
    for b in p["news_blocks"]:
        b["paragraph"] = q.tidy(b["paragraph"])
    return p


def met():
    d = load("5278329")
    p = tidy_post(copy.deepcopy(d["post"]))
    b = p["news_blocks"]
    b[0]["paragraph"] = b[0]["paragraph"].replace(
        "이전 기준과의 비교는 큐넷 출제기준 메뉴에서 확인하실 수 있습니다.",
        "기존 기상기사와 비교한 과목 변화는 아래 그림으로 정리했습니다.")
    b[1]["paragraph"] += (" 기존 기상기사 필기는 기상관측법, 대기물리학, 대기운동학, 기후학, 일기분석 및 예보론의 5과목이었습니다"
                          "(「" + LAW + "」 첨부 자료).")
    b[1]["image"] = img("p6_met_written")
    b[4]["paragraph"] += " 기존 실기 과목명은 일기분석 및 예보 실무였습니다."
    b[4]["image"] = img("p7_met_practical")
    p["outro"] = p["outro"].replace("등록), ", f"등록)과 「{LAW}」(2026.10.08.) 첨부 자료, ", 1)
    return d["item"], p


def city():
    d = load("5278140")
    p = copy.deepcopy(d["post"])
    p["news_blocks"][1]["image"] = img("p4_city_written")
    p["news_blocks"][3]["image"] = img("p5_city_practical")
    return d["item"], p


def safety():
    d = load("5278328")
    p = copy.deepcopy(d["post"])
    # 방재기사 그림은 방재기사 단독 글에 넣는다(2026-12-01: 세 번째 그림 붙여넣기가 두 번 연속 실패)
    for i, n in ((0, "p1_safety"), (2, "p2_safety_ind")):
        p["news_blocks"][i]["image"] = img(n)
    return d["item"], p


def bangjae():
    item = ["5278328-bangjae", "2026.10.08", LAW]
    p = {
        "title": "2027년 방재기사 필기 4과목으로, 방재사업 과목 빠진다",
        "category": "공지사항", "no_images": True, "no_banner": True,
        "summary": "\n".join([
            "2027.1.1.부터 방재기사 필기시험이 5과목에서 4과목으로 바뀝니다.",
            "재난관리, 방재시설, 재해분석, 재해대책은 그대로이고 방재사업 과목이 빠집니다.",
            "2027년 방재기사는 정기 기사 2회와 3회에만 시행하며 1회 시험은 없습니다.",
        ]),
        "intro": ("우리 학과 학생이 많이 준비하는 방재기사의 필기 과목이 2027년부터 바뀝니다. "
                  "한국산업인력공단이 2026.10.08. 큐넷 공지사항에 올린 「" + LAW + "」의 첨부 자료와 "
                  "2027년도 국가기술자격검정 시행계획 공고를 바탕으로 정리했습니다."),
        "news_blocks": [
            {"heading": "필기 과목, 이렇게 바뀝니다",
             "paragraph": ("2026.12.31.까지는 재난관리, 방재시설, 재해분석, 재해대책, 방재사업의 5과목입니다. "
                           "2027.1.1.부터는 방재사업이 빠지고 재난관리, 방재시설, 재해분석, 재해대책의 4과목이 됩니다. "
                           "남는 네 과목은 이름이 그대로입니다."),
             "image": img("p3_bangjae")},
            {"heading": "적용 시점과 근거",
             "paragraph": ("국가기술자격법 시행규칙 개정(고용노동부령 제483호, 2026.9.7.)에 따른 변경이며 2027.1.1.부터 적용됩니다. "
                           "공지 자료의 표에는 방재기사가 '필기 과목개편'으로만 적혀 있고 실기 변경은 나오지 않습니다. "
                           "과목별 문항 수와 시험시간도 이 자료에는 없으니 큐넷 출제기준 자료실에서 확인해 주세요.")},
            {"heading": "2027년 시험 일정",
             "paragraph": ("2027년 방재기사는 정기 기사 2회와 3회에만 시행합니다. "
                           "2회 필기는 4.12.~4.15. 접수, 5.7.~5.26. 시험, 6.2. 발표이고, "
                           "3회 필기는 7.20.~7.23. 접수, 8.13.~9.1. 시험, 9.8. 발표입니다. "
                           "필답형 실기는 2회가 7.10.(토), 3회가 11.6.(토)입니다(2027년도 국가기술자격검정 시행계획 공고 기준).")},
            {"heading": "원문 확인 방법",
             "paragraph": ("과목 변경은 큐넷 고객지원 > 공지사항의 「" + LAW + "」(2026.10.08. 등록) 첨부 파일 "
                           "「27-28 법령개정사항(연도별 적용사항 알림)」에 있습니다. 과목별 세부 항목은 큐넷 고객지원 > 자료실 > "
                           "출제기준에서 방재기사를 검색하면 볼 수 있습니다.")},
        ],
        "faq": "\n".join([
            "Q. 방재기사 실기도 바뀌나요?",
            "A. 이번 공지 자료에는 필기 과목 개편만 나오고 실기 변경은 없습니다.",
            "Q. 2027년 1회에 방재기사를 볼 수 있나요?",
            "A. 없습니다. 2027년 방재기사는 정기 기사 2회와 3회에만 시행합니다.",
            "Q. 변경 근거는 무엇인가요?",
            "A. 국가기술자격법 시행규칙 개정(고용노동부령 제483호, 2026.9.7.)입니다.",
        ]),
        "outro": (f"출처: 큐넷(Q-Net) 공지사항 「{LAW}」(2026.10.08. 등록)과 첨부 「27-28 법령개정사항(연도별 적용사항 알림)」, "
                  f"2027년도 국가기술자격검정 시행계획 공고, {LIST10} . "
                  "출제기준은 큐넷 공지와 첨부 파일이 기준이니 시험 준비 전에 원문을 꼭 확인해 주세요."),
        "tags": ["세명대학교", "재난안전학과", "출제기준", "큐넷", "방재기사", "2027년 과목개편",
                 "필기시험", "재난관리", "국가기술자격", "방재"],
    }
    return item, p


BUILD = {"met": met, "city": city, "safety": safety, "bangjae": bangjae}

if __name__ == "__main__":
    if "--go" not in sys.argv:
        for k, f in BUILD.items():
            item, p = f()
            imgs = [b["image"] for b in p["news_blocks"] if b.get("image")]
            assert all(os.path.exists(x) for x in imgs), imgs
            print(k, p["title"], [os.path.basename(x) for x in imgs])
        sys.exit()
    key = sys.argv[sys.argv.index("--go") + 1]
    item, p = BUILD[key]()
    from publish_naver import publish
    publish(dict(p), dry_run=False)
    url = q.verify_naver(p["title"])
    st = q._state()
    rec = st["posted"].get(item[0], {})
    st["posted"][item[0]] = {**rec, "date": item[1], "title": item[2], "post_title": p["title"], "url": url,
                             "at": time.strftime("%Y-%m-%d %H:%M"), "infographic": True,
                             "replaced": rec.get("url", "")}
    q._save(st)
    print("URL", url)
