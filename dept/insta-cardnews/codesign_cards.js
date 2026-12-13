// Codesign(CE.SDK) 카드뉴스 페이지 빌더 — render_cards_codesign.py 가 D 를 채워 edit 로 실행한다.
// 디자인: 2026-11-30 기말고사 유의사항 카드뉴스 v2(짙은 남색 + 호박색 강조)를 틀로 삼았다.
// 줄바꿈은 파이썬이 실제 글꼴 폭으로 계산해 줄 구분 문자로 넣어 보낸다(CE.SDK 는 한글 단어 중간에서 끊는다).
// D = { fonts:{pre, kop}, logo, chip, total, pages:[{kind, n, ...}] }
const PRE = { name: 'Pretendard', fonts: [{ uri: D.fonts.pre, subFamily: 'Bold', weight: 'bold', style: 'normal' }] };
const KOP = { name: 'KoPubWorld Dotum Bold', fonts: [{ uri: D.fonts.kop, subFamily: 'Bold', weight: 'bold', style: 'normal' }] };
await engine.design.font({ uri: PRE.fonts[0].uri });
await engine.design.font({ uri: KOP.fonts[0].uri });
const fP = { typeface: PRE, uri: PRE.fonts[0].uri };
const fK = { typeface: KOP, uri: KOP.fonts[0].uri };
const hex = (h, a = 1) => ({ r: parseInt(h.slice(1,3),16)/255, g: parseInt(h.slice(3,5),16)/255, b: parseInt(h.slice(5,7),16)/255, a });
const C = { bg: '#0E1A2B', ink: '#FFFFFF', accent: '#F5B841', sub: '#8FA3BF', body: '#C9D4E3', rule: '#2A3B55' };
const W = 1080, M = 96, LIMIT = 900;
const pad2 = (n) => String(n).padStart(2, '0');
if (!(await engine.design.findByType('stack')).length) engine.scene.create('VerticalStack');
const stack = (await engine.design.findByType('stack'))[0];
const out = [];

for (const P of D.pages) {
  const sfx = 'P' + P.n;
  for (const old of await engine.design.findByName('page' + sfx)) await engine.design.destroy(old);
  const page = await engine.design.create({ type: 'page', name: 'page' + sfx, props: { width: W, height: W, fill: { type: 'color', color: { value: hex(C.bg) } } } }, { parent: stack });
  const mk = async (name, props) => {
    await engine.design.create({ type: props.text ? 'text' : 'graphic', name: name + sfx, props }, { parent: page });
    return (await engine.design.findByName(name + sfx))[0];
  };
  const T = (font, string, size, color, lh, extra = {}) => ({ font, weight: 'bold', string, fontSize: size + 'px', lineHeight: { visual: lh }, color, ...extra });
  const rangesOf = (s, words, color) => (words || []).map(w => { const f = s.indexOf(w); return { from: f, to: f + w.length, color }; }).filter(x => x.from >= 0);
  const rightAlign = async (b) => { const { width } = await engine.design.measure(b); const { position } = await engine.design.getProps(b, ['position']); await engine.design.setProps(b, { position: { x: W - M - width, y: position.y } }); };

  // 게이트웨이 디오라마 그림(2026-12-13) — 글자보다 먼저 만들어 맨 아래에 깐다. 남색 덮개는 파이썬이 구워 둔다.
  const off = P.img ? P.img.off : 0;
  if (P.img) await mk('aiimg', { width: W, height: P.img.h, position: { x: 0, y: 0 }, shape: 'rect', fill: { type: 'image', uri: P.img.uri } });

  // 공통 틀: 위쪽 칩·쪽번호, 아래쪽 줄·로고·넘겨 보기
  if (P.kind !== 'cover' && !P.img) {
    const ghost = await mk('ghost', { widthMode: 'Auto', heightMode: 'Auto', position: { x: 600, y: 40 }, text: T(fP, pad2(P.n), 300, hex(C.accent, 0.05), 1.0) });
    const gm = await engine.design.measure(ghost);
    await engine.design.setProps(ghost, { position: { x: W - gm.width + 20, y: 60 } });
  }
  await mk('label', { widthMode: 'Auto', heightMode: 'Auto', position: { x: M, y: M }, text: T(fP, D.chip, 26, hex(P.img ? C.ink : C.sub), 1.3) });
  await rightAlign(await mk('pager', { widthMode: 'Auto', heightMode: 'Auto', position: { x: 900, y: M }, text: T(fP, pad2(P.n) + ' / ' + pad2(D.total), 26, hex(P.img ? C.ink : C.sub), 1.3, { letterSpacing: 0.06 }) }));
  await mk('rulebot', { width: W - 2*M, height: 2, position: { x: M, y: 924 }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.rule) } } });
  if (D.logo) await mk('logo', { width: 188, height: 52, position: { x: M, y: 952 }, shape: 'rect', fill: { type: 'image', uri: D.logo } });
  if (P.img) await rightAlign(await mk('ainote', { widthMode: 'Auto', heightMode: 'Auto', position: { x: 800, y: P.kind === 'cover' ? 236 : P.img.h - 70 }, text: T(fP, 'AI 생성 그림', 20, hex(C.ink, 0.85), 1.3) }));
  if (P.n < D.total) await rightAlign(await mk('swipe', { widthMode: 'Auto', heightMode: 'Auto', position: { x: 800, y: 962 }, text: T(fP, '넘겨 보기 →', 26, hex(C.sub), 1.3) }));

  let y;
  if (P.kind === 'cover') {
    await mk('accentbar', { width: 64, height: 8, position: { x: M, y: 300 }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.accent) } } });
    if (P.kicker) await mk('kicker', { widthMode: 'Auto', heightMode: 'Auto', position: { x: M, y: 336 }, text: T(fP, P.kicker, 30, hex(C.accent), 1.3) });
    const t = await mk('title', { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y: 400 }, text: T(fP, P.title, P.titleSize, hex(C.ink), 1.22, { letterSpacing: -0.02, ranges: rangesOf(P.title, P.hl, hex(C.accent)) }) });
    const tm = await engine.design.measure(t);
    y = tm.y + tm.height + 44;
    if (P.body) {
      const b = await mk('body', { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y }, text: T(fK, P.body, P.bodySize, hex(C.body), 1.55, { paragraphSpacing: 0.5 }) });
      const bm = await engine.design.measure(b);
      y = bm.y + bm.height;
    }
  } else {
    await mk('accentbar', { width: 64, height: 8, position: { x: M, y: 186 + off }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.accent) } } });
    const head = await mk('heading', { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y: 214 + off }, text: T(fP, P.heading, P.headSize, hex(C.ink), 1.2, { letterSpacing: -0.02 }) });
    const hm = await engine.design.measure(head);
    y = hm.y + hm.height + 36;
    const gap = P.rowGap;
    for (let i = 0; i < P.rows.length; i++) {
      const r = P.rows[i];
      await mk('rule' + i, { width: W - 2*M, height: 2, position: { x: M, y }, shape: 'rect', fill: { type: 'color', color: { value: hex(C.rule) } } });
      y += gap;
      let h = 0;
      if (P.mode === 'list') {          // 번호 + 문장(요약·핵심 포인트)
        await mk('num' + i, { widthMode: 'Auto', heightMode: 'Auto', position: { x: M, y: y + 4 }, text: T(fP, pad2(i + 1), 26, hex(C.accent), 1.3) });
        let yy = y;
        if (r.title) {
          const t = await mk('title' + i, { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M - 80, position: { x: M + 80, y: yy }, text: T(fP, r.title, P.titleSize, hex(C.ink), 1.3) });
          yy += (await engine.design.measure(t)).height + 6;
        }
        if (r.body) {
          const b = await mk('body' + i, { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M - 80, position: { x: M + 80, y: yy }, text: T(fK, r.body, P.bodySize, hex(r.title ? C.body : C.ink), 1.45) });
          yy += (await engine.design.measure(b)).height;
        }
        h = yy - y;
      } else if (P.mode === 'rows') {   // 왼쪽 소제목 + 오른쪽 설명
        const colX = M + P.colW;
        const t = await mk('title' + i, { widthMode: 'Absolute', heightMode: 'Auto', width: P.colW - 30, position: { x: M, y }, text: T(fP, r.title, P.titleSize, hex(C.accent), 1.3) });
        const off = (P.titleSize - P.bodySize) * 0.5;
        const b = await mk('body' + i, { widthMode: 'Absolute', heightMode: 'Auto', width: W - M - colX, position: { x: colX, y: y + off }, text: T(fK, r.body, P.bodySize, hex(C.body), 1.45, { paragraphSpacing: 0.25 }) });
        h = Math.max((await engine.design.measure(t)).height, (await engine.design.measure(b)).height + off);
      } else {                          // para: 문단만
        const b = await mk('body' + i, { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y }, text: T(fK, r.body, P.bodySize, hex(C.body), 1.5, { paragraphSpacing: 0.25 }) });
        h = (await engine.design.measure(b)).height;
      }
      y += h + gap;
    }
    if (P.cta) {
      const c = await mk('cta', { widthMode: 'Absolute', heightMode: 'Auto', width: W - 2*M, position: { x: M, y: y + 12 }, text: T(fK, P.cta, 28, hex(C.accent), 1.4) });
      const cm = await engine.design.measure(c);
      y = cm.y + cm.height;
    }
  }
  out.push({ n: P.n, page, bottom: Math.round(y), over: y > LIMIT });
}
return { type: 'text', text: 'CARDS ' + JSON.stringify(out) };
