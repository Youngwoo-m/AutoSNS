// 출제기준 변경 비교 인포그래픽(변경 전 → 변경 후) 한 쪽 — make_infographics.py 가 D 를 채워 edit 로 실행한다.
// D = { fonts:{pre,kop}, logo, P:{ name, chip, title, sub, lhead, rhead, left:[s], right:[s], map:[i|-1]|null,
//        hl:[i], facts:[[label,value]], source } }  (문자열 줄바꿈은 파이썬이 실제 글꼴 폭으로 줄 구분 문자로 넣음)
const PRE = { name: 'Pretendard', fonts: [{ uri: D.fonts.pre, subFamily: 'Bold', weight: 'bold', style: 'normal' }] };
const KOP = { name: 'KoPubWorld Dotum Bold', fonts: [{ uri: D.fonts.kop, subFamily: 'Bold', weight: 'bold', style: 'normal' }] };
await engine.design.font({ uri: PRE.fonts[0].uri });
await engine.design.font({ uri: KOP.fonts[0].uri });
const fP = { typeface: PRE, uri: PRE.fonts[0].uri };
const fK = { typeface: KOP, uri: KOP.fonts[0].uri };
const hex = (h, a = 1) => ({ r: parseInt(h.slice(1,3),16)/255, g: parseInt(h.slice(3,5),16)/255, b: parseInt(h.slice(5,7),16)/255, a });
const C = { bg: '#0E1A2B', ink: '#FFFFFF', accent: '#F5B841', sub: '#8FA3BF', body: '#C9D4E3', rule: '#2A3B55',
            box: '#16263D', boxHi: '#3A2F14', line: '#4A5D7A', dim: '#5C6B82' };
const P = D.P, W = 1080, H = 1350, M = 80, BW = 400, XL = M, XR = W - M - BW, GAP = 18;
if (!(await engine.design.findByType('stack')).length) engine.scene.create('VerticalStack');
const stack = (await engine.design.findByType('stack'))[0];
const sfx = '_' + P.name;
for (const old of await engine.design.findByName('page' + sfx)) await engine.design.destroy(old);
const page = await engine.design.create({ type: 'page', name: 'page' + sfx,
  props: { width: W, height: H, fill: { type: 'color', color: { value: hex(C.bg) } } } }, { parent: stack });
let k = 0;
const mk = async (props) => {
  const name = 'b' + (k++) + sfx;
  await engine.design.create({ type: props.text ? 'text' : 'graphic', name, props }, { parent: page });
  return (await engine.design.findByName(name))[0];
};
const T = (font, string, size, color, lh, extra = {}) => ({ font, weight: 'bold', string, fontSize: size + 'px', lineHeight: { visual: lh }, color, ...extra });
const rect = (x, y, w, h, col) => mk({ width: w, height: h, position: { x, y }, shape: 'rect', fill: { type: 'color', color: { value: hex(col) } } });
const txt = async (x, y, w, s, font, size, col, lh, extra) => {
  const b = await mk({ widthMode: w ? 'Absolute' : 'Auto', heightMode: 'Auto', ...(w ? { width: w } : {}), position: { x, y }, text: T(font, s, size, hex(col), lh, extra) });
  return [b, await engine.design.measure(b)];
};

// 머리: 칩, 강조 막대, 제목, 부제
await txt(M, 64, 0, P.chip, fP, 26, C.sub, 1.3);
await rect(M, 132, 64, 8, C.accent);
const [, tm] = await txt(M, 160, W - 2*M, P.title, fP, 58, C.ink, 1.2, { letterSpacing: -0.02 });
let y = tm.y + tm.height + 18;
if (P.sub) { const [, sm] = await txt(M, y, W - 2*M, P.sub, fK, 30, C.body, 1.45); y = sm.y + sm.height; }
y += 52;

// 열 머리
await txt(XL, y, BW, P.lhead, fP, 28, C.sub, 1.3);
await txt(XR, y, BW, P.rhead, fP, 28, C.accent, 1.3);
y += 50;
await rect(XL, y, BW, 3, C.line);
await rect(XR, y, BW, 3, C.accent);
y += 24;
const top = y;

// 상자 한 개: 배경 → 글자(측정해 높이 결정)
const box = async (x, yy, s, hi, dim, center = null, floorY = 0) => {
  const bg = await rect(x, yy, BW, 80, hi ? C.boxHi : C.box);
  const strip = hi ? await rect(x, yy, 8, 80, C.accent) : null;
  const [t, m] = await txt(x + 32, yy + 22, BW - 56, s, fK, 28, dim ? C.dim : (hi ? C.accent : C.ink), 1.35);
  const h = Math.max(84, m.height + 44);
  if (center !== null) yy = Math.max(floorY, center - h / 2);
  await engine.design.setProps(bg, { height: h, position: { x, y: yy } });
  if (strip) await engine.design.setProps(strip, { height: h, position: { x, y: yy } });
  await engine.design.setProps(t, { position: { x: x + 32, y: yy + (h - m.height) / 2 } });
  return { y: yy, h, c: yy + h / 2 };
};

const hiL = new Set();
if (P.map) P.map.forEach((r, i) => { if (r >= 0 && P.hl.includes(r)) hiL.add(i); });
const L = [];
for (let i = 0; i < P.left.length; i++) {
  const removed = P.map && P.map[i] < 0;
  L.push(await box(XL, L.length ? L[L.length-1].y + L[L.length-1].h + GAP : top, P.left[i], hiL.has(i), removed));
}
// 오른쪽: 대응하는 왼쪽 상자들의 가운데에 맞추되 겹치면 아래로 민다
const R = [];
let floor = top;
for (let j = 0; j < P.right.length; j++) {
  let cen = null;
  if (P.map) {
    const src = P.map.map((r, i) => r === j ? L[i].c : null).filter(v => v !== null);
    if (src.length && P.align !== 'top') cen = src.reduce((a, b) => a + b, 0) / src.length;
  }
  const b = await box(XR, floor, P.right[j], P.hl.includes(j), false, cen, floor);
  R.push(b);
  floor = b.y + b.h + GAP;
}

// 연결선(꺾은선) 또는 가운데 화살표
const x0 = XL + BW, x1 = XR, span = x1 - x0;
const arrowHead = async (xe, ye, col) => mk({ width: 18, height: 22, position: { x: xe - 18, y: ye - 11 },
  shape: { type: 'vector_path', vector_path: { path: 'M 0,0 L 100,50 L 0,100 Z', width: 100, height: 100, fillRule: 'NonZero' } },
  fill: { type: 'color', color: { value: hex(col) } } });
if (P.map) {
  for (let i = 0; i < L.length; i++) {
    const j = P.map[i];
    if (j < 0) {   // 빠지는 과목: 가운데에 '삭제' 표시
      await rect(x0 + 8, L[i].c - 1.5, 30, 3, C.dim);
      const [b, m] = await txt(0, 0, 0, '삭제', fP, 24, C.dim, 1.2);
      await engine.design.setProps(b, { position: { x: x0 + 46, y: L[i].c - m.height / 2 } });
      continue;
    }
    const col = P.hl.includes(j) ? C.accent : C.line;
    const ya = L[i].c, yb = R[j].c, xm = x0 + 24 + (span - 64) * (j + 1) / (R.length + 1);
    if (Math.abs(ya - yb) < 2) { await rect(x0, ya - 2, span - 16, 4, col); }
    else {
      await rect(x0, ya - 2, xm - x0 + 2, 4, col);
      await rect(xm - 2, Math.min(ya, yb) - 2, 4, Math.abs(ya - yb) + 4, col);
      await rect(xm, yb - 2, x1 - xm - 16, 4, col);
    }
    await arrowHead(x1 - 2, yb, col);
  }
} else {
  const yl = L[L.length-1].y + L[L.length-1].h, yr = R[R.length-1].y + R[R.length-1].h;
  const cy = (top + Math.max(yl, yr)) / 2;
  await rect(x0 + 16, cy - 3, span - 40, 6, C.accent);
  await arrowHead(x1 - 8, cy, C.accent);
}
y = Math.max(L[L.length-1].y + L[L.length-1].h, R[R.length-1].y + R[R.length-1].h) + 56;

// 사실 띠: 왼쪽 항목명 + 오른쪽 값
for (const [lab, val] of P.facts) {
  await rect(M, y, W - 2*M, 2, C.rule);
  y += 20;
  const [, lm] = await txt(M, y, 200, lab, fP, 26, C.accent, 1.35);
  const [, vm] = await txt(M + 220, y, W - 2*M - 220, val, fK, 26, C.body, 1.4);
  y += Math.max(lm.height, vm.height) + 20;
}

// 바닥: 줄, 로고, 출처
await rect(M, y, W - 2*M, 2, C.rule);
y += 26;
if (D.logo) await mk({ width: 188, height: 52, position: { x: M, y }, shape: 'rect', fill: { type: 'image', uri: D.logo } });
const [, fm] = await txt(M + 220, y, W - 2*M - 220, P.source, fK, 21, C.sub, 1.4);
const PH = Math.round(Math.max(y + 52, fm.y + fm.height) + 64);
await engine.design.setProps(page, { height: PH });
return { type: 'text', text: 'PAGE ' + JSON.stringify({ page, over: false, bottom: PH }) };
