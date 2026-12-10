// 배포 직전(firebase.json hosting.predeploy) 각 문제 페이지의 published.json 을 읽어
// "발행된 문제" 목록을 index.html 에 미리 써 넣는다. 검색엔진이 자바스크립트를 실행하지 않아도
// 문제 제목을 읽게 하려는 것. 브라우저에서는 app.js 가 같은 모양으로 다시 그린다.
// 사용: node prerender-published.js   (몇 번 실행해도 결과가 같다)
const fs = require("fs");
const path = require("path");

const PAGES = {
  "questions": "측량및지형공간정보기술사",
  "civil-questions": "토목시공기술사",
  "building-questions": "건축시공기술사",
  "safety-questions": "건설안전기술사",
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const LIST_LINE = /^<div id="answer-list" class="answer-list" aria-live="polite">.*$/m;

function itemHtml(item) {
  let url;
  try { url = new URL(item.url); } catch { return ""; }
  if (url.protocol !== "https:" || url.hostname !== "na-geoai.tistory.com") return ""; // app.js 와 같은 조건
  const badge = item.kind === "request"
    ? '<span class="badge request-badge">친구 요청</span>'
    : `<span class="badge">하루 한 문제${item.day ? ` · ${esc(item.day)}일차` : ""}</span>`;
  const date = esc(item.date);
  const pdf = item.tracingPdf ? '<span class="pdf">모범답안 + 따라쓰기 PDF</span>' : "";
  return `<a class="answer" href="${esc(url.href)}" target="_blank" rel="noopener"><div class="answer-meta">${badge}<time datetime="${date}">${date.replaceAll("-", ".")}</time></div>`
    + `<h3>${esc(item.title)} ↗</h3><p>${esc((item.tags || []).join(" · "))}</p>${pdf}</a>`;
}

let failed = false;
for (const [dir, exam] of Object.entries(PAGES)) {
  const htmlPath = path.join(__dirname, dir, "index.html");
  const jsonPath = path.join(__dirname, dir, "published.json");
  try {
    const items = JSON.parse(fs.readFileSync(jsonPath, "utf8")).items || [];
    const cards = items.map(itemHtml).filter(Boolean);
    const body = cards.length ? cards.join("") : `<p class="empty">공개 발행된 ${exam} 답안이 추가되면 이곳에 표시됩니다.</p>`;
    let html = fs.readFileSync(htmlPath, "utf8");
    if (!LIST_LINE.test(html)) throw new Error("answer-list 줄을 찾지 못함");
    html = html.replace(LIST_LINE, () => `<div id="answer-list" class="answer-list" aria-live="polite">${body}</div>`);
    html = html.replace(/(<span class="total" id="total">)[^<]*(<\/span>)/, `$1${cards.length}문제$2`);
    fs.writeFileSync(htmlPath, html);
    console.log(`발행 목록 미리 그림: ${dir} ${cards.length}개`);
  } catch (e) {
    // 목록을 못 그려도 배포는 막지 않는다(브라우저에서는 app.js 가 그린다).
    console.error(`발행 목록 미리 그리기 실패(${dir}): ${e.message}`);
    failed = true;
  }
}
// 홈(index.html)의 "최근 정리한 기출 답안" — 네 과목 published.json 에서 최신 8개(2026-12-09).
try {
  const all = [];
  for (const [dir, exam] of Object.entries(PAGES)) {
    const items = JSON.parse(fs.readFileSync(path.join(__dirname, dir, "published.json"), "utf8")).items || [];
    for (const it of items) {
      try { if (new URL(it.url).hostname !== "na-geoai.tistory.com") continue; } catch { continue; }
      all.push({ ...it, exam });
    }
  }
  all.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  const cards = all.slice(0, 8).map((it) => `<a class="post" href="${esc(it.url)}" target="_blank" rel="noopener">`
    + `<div class="meta"><time datetime="${esc(it.date)}">${esc(it.date).replaceAll("-", ".")}</time><span class="tag">${esc(it.exam)}</span></div>`
    + `<p class="t">${esc(it.title)}</p></a>`);
  const homePath = path.join(__dirname, "index.html");
  let home = fs.readFileSync(homePath, "utf8");
  const HOME_LIST = /<div class="posts" id="home-latest">[\s\S]*?<\/div>(?=\s*<\/(?:section|div)>)/; // 2026-12-10 홈 디자인 개편: 목록 뒤가 </section> 또는 </div>
  if (!HOME_LIST.test(home)) throw new Error("home-latest 자리를 찾지 못함");
  if (cards.length) {
    home = home.replace(HOME_LIST, () => `<div class="posts" id="home-latest">${cards.join("")}</div>`);
    fs.writeFileSync(homePath, home);
  }
  console.log(`홈 최근 답안 미리 그림: ${cards.length}개`);
} catch (e) {
  console.error(`홈 최근 답안 미리 그리기 실패: ${e.message}`);
  failed = true;
}
if (failed) console.error("일부 페이지는 이전 목록 그대로 배포됩니다.");
