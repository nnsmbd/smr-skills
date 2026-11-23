// Обложки portfolio-site, нарисованные кодом (SVG). Вариант — window.VARIANT = 'a' | 'b' | 'c'.
const W = 1600, H = 900;
const C = { bg: '#0A0A0A', surf: '#111111', line: '#262626', acc: '#9E2E31', hot: '#C14649', ink: '#FAFAFA' };
let seed = 7;
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const r = (a, b) => a + rnd() * (b - a);
const svg = [];
const add = (s) => svg.push(s);

function defs() {
  add(`<defs>
  <filter id="grain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3" result="n"/>
    <feColorMatrix type="saturate" values="0"/>
    <feComponentTransfer><feFuncA type="table" tableValues="0 0.07"/></feComponentTransfer>
  </filter>
  <filter id="rough" x="-5%" y="-5%" width="110%" height="110%">
    <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="3" seed="9" result="t"/>
    <feDisplacementMap in="SourceGraphic" in2="t" scale="7"/>
  </filter>
  <filter id="print" x="-5%" y="-5%" width="110%" height="110%">
    <feTurbulence type="fractalNoise" baseFrequency="1.4" numOctaves="1" seed="5" result="s"/>
    <feComponentTransfer in="s" result="m"><feFuncA type="discrete" tableValues="1 1 1 0 1 1 0 1"/></feComponentTransfer>
    <feComposite in="SourceGraphic" in2="m" operator="in" result="c"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.03" numOctaves="2" seed="11" result="t"/>
    <feDisplacementMap in="c" in2="t" scale="5"/>
  </filter>
  <pattern id="dots" width="7" height="7" patternUnits="userSpaceOnUse">
    <circle cx="3.5" cy="3.5" r="1.5" fill="${C.acc}"/>
  </pattern>
  <pattern id="dotsInk" width="9" height="9" patternUnits="userSpaceOnUse">
    <circle cx="4.5" cy="4.5" r="1.1" fill="${C.ink}" opacity="0.5"/>
  </pattern>
  <radialGradient id="fade" cx="50%" cy="50%" r="50%">
    <stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/>
  </radialGradient>
  <mask id="fadeMask"><rect width="${W}" height="${H}" fill="url(#fade)"/></mask>
</defs>`);
}

// Фирменный глаз: концентрические рваные кольца, зерно, пустой зрачок.
function eye(cx, cy, R, opts = {}) {
  const rings = opts.rings ?? 34;
  const pupil = R * (opts.pupil ?? 0.3);
  let g = `<g filter="url(#print)">`;
  g += `<circle cx="${cx}" cy="${cy}" r="${R}" fill="url(#dots)" opacity="0.35"/>`;
  for (let i = 0; i < rings; i++) {
    const rr = pupil + (R - pupil) * (i / (rings - 1));
    const circ = 2 * Math.PI * rr;
    const dash = [];
    let total = 0;
    while (total < circ) {
      const on = r(8, 60), off = r(3, 18);
      dash.push(on.toFixed(1), off.toFixed(1));
      total += on + off;
    }
    const col = i > rings * 0.45 && i < rings * 0.8 && rnd() < 0.35 ? C.hot : C.acc;
    g += `<circle cx="${cx}" cy="${cy}" r="${rr.toFixed(1)}" fill="none" stroke="${col}"
      stroke-width="${r(2, 6).toFixed(1)}" stroke-dasharray="${dash.join(' ')}"
      stroke-dashoffset="${r(0, 200).toFixed(0)}" opacity="${r(0.6, 1).toFixed(2)}"/>`;
  }
  g += `<circle cx="${cx}" cy="${cy}" r="${pupil}" fill="${C.bg}"/>`;
  g += `<circle cx="${cx - pupil * 0.15}" cy="${cy - pupil * 0.2}" r="${pupil * 0.06}" fill="none" stroke="${C.hot}" stroke-width="2"/>`;
  g += `</g>`;
  return g;
}

// Окно браузера: рамка, верхняя полоса, плашка-силуэт (не человек) и полоса заголовка.
function browser(x, y, w, h, o = {}) {
  const stroke = o.stroke ?? C.ink;
  const op = o.opacity ?? 1;
  const sw = o.sw ?? 2;
  const fill = o.fill ?? 'none';
  const bar = h * 0.09;
  const ph = o.photo ?? { px: 0.56, pw: 0.34, py: 0.2, ph: 0.8 };
  let g = `<g opacity="${op}" filter="url(#rough)">`;
  g += `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
  g += `<line x1="${x}" y1="${y + bar}" x2="${x + w}" y2="${y + bar}" stroke="${stroke}" stroke-width="${sw}"/>`;
  for (let i = 0; i < 3; i++) g += `<circle cx="${x + bar * (0.6 + i * 0.6)}" cy="${y + bar / 2}" r="${bar * 0.16}" fill="none" stroke="${stroke}" stroke-width="${sw * 0.8}"/>`;
  // плашка-силуэт: арка, без лица
  const sx = x + w * ph.px, sy = y + h * ph.py, sWid = w * ph.pw, sHei = h * ph.ph - (sy - y) + y - y;
  const bottom = y + h - sw;
  g += `<path d="M${sx} ${bottom} L${sx} ${sy + sWid / 2} A${sWid / 2} ${sWid / 2} 0 0 1 ${sx + sWid} ${sy + sWid / 2} L${sx + sWid} ${bottom} Z"
    fill="${o.photoFill ?? 'url(#dotsInk)'}" stroke="${stroke}" stroke-width="${sw * 0.7}"/>`;
  g += `<rect x="${x + w * 0.07}" y="${y + h * 0.36}" width="${w * 0.4}" height="${h * 0.09}" fill="${o.barFill ?? C.acc}"/>`;
  g += `<rect x="${x + w * 0.07}" y="${y + h * 0.5}" width="${w * 0.28}" height="${h * 0.035}" fill="${stroke}" opacity="0.5"/>`;
  g += `<rect x="${x + w * 0.07}" y="${y + h * 0.64}" width="${w * 0.14}" height="${h * 0.07}" fill="none" stroke="${C.acc}" stroke-width="${sw}"/>`;
  g += `</g>`;
  return g;
}

function variantA() {
  // 8 слоёв одного первого экрана со сдвигами
  const base = { x: 640, y: 210, w: 640, h: 420 };
  const shifts = [
    { dx: -150, dy: 40, s: 0.92 }, { dx: 120, dy: -30, s: 1.0 }, { dx: -60, dy: -70, s: 1.12 },
    { dx: 70, dy: 70, s: 0.85 }, { dx: -20, dy: 10, s: 1.05, photo: { px: 0.6, pw: 0.36, py: 0.12 } },
    { dx: 180, dy: 20, s: 0.95, photo: { px: 0.5, pw: 0.3, py: 0.42 } },
    { dx: -110, dy: -10, s: 1.0, photo: { px: 0.62, pw: 0.42, py: 0.1 } },
    { dx: 30, dy: -20, s: 1.0 },
  ];
  shifts.forEach((t, i) => {
    const w = base.w * t.s, h = base.h * t.s;
    const last = i === shifts.length - 1;
    add(browser(base.x + t.dx - (w - base.w) / 2, base.y + t.dy - (h - base.h) / 2, w, h, {
      opacity: last ? 1 : 0.16 + i * 0.05,
      stroke: last ? C.ink : (i % 2 ? C.acc : C.ink),
      sw: last ? 2.4 : 1.6,
      fill: last ? 'rgba(17,17,17,0.85)' : 'none',
      photo: t.photo,
      photoFill: last ? 'url(#dotsInk)' : 'none',
      barFill: last ? C.acc : 'rgba(158,46,49,0.5)',
    }));
  });
  // рваные красные штрихи-следы перетаскивания
  for (let i = 0; i < 14; i++) {
    const y = r(180, 720), x = r(520, 1180);
    add(`<line x1="${x}" y1="${y}" x2="${x + r(60, 220)}" y2="${y + r(-6, 6)}" stroke="${C.acc}" stroke-width="${r(1, 4)}" opacity="${r(0.3, 0.8)}" filter="url(#print)"/>`);
  }
  add(eye(1420, 735, 105, { rings: 18, pupil: 0.34 }));
}

function variantB() {
  // большой полузакрытый глаз на фоне
  add(`<g opacity="0.28">${eye(1180, 470, 520, { rings: 40, pupil: 0.28 })}</g>`);
  // веко закрывает верхнюю половину
  add(`<path d="M560 470 Q1180 -120 1800 470 L1800 0 L560 0 Z" fill="${C.bg}"/>`);
  add(`<path d="M560 470 Q1180 -120 1800 470" fill="none" stroke="${C.acc}" stroke-width="9" filter="url(#print)"/>`);
  for (let i = 0; i < 26; i++) { const tx = 640 + i * 44; const ty = 470 - Math.sin((tx - 560) / 1240 * Math.PI) * 300; add(`<line x1="${tx}" y1="${ty}" x2="${tx + r(-10, 10)}" y2="${ty - r(18, 40)}" stroke="${C.acc}" stroke-width="3" filter="url(#print)"/>`); }
  // окно сайта — идеальное, изолированное
  const x = 820, y = 300, w = 500, h = 330;
  add(`<rect x="${x - 30}" y="${y - 30}" width="${w + 60}" height="${h + 60}" fill="none" stroke="${C.ink}" stroke-width="1" opacity="0.08"/>`);
  add(browser(x, y, w, h, { fill: C.surf, stroke: C.ink, sw: 2.2 }));
  // нити-ссылки от краёв, обрываются до окна
  const target = { x: x + w / 2, y: y + h / 2 };
  const starts = [[560, 80], [600, 860], [1600, 120], [1600, 780], [900, 0], [1250, 900], [1600, 450], [700, 450]];
  const pad = 70;
  const inside = (px, py) => px > x - pad && px < x + w + pad && py > y - pad && py < y + h + pad;
  starts.forEach(([sx, sy]) => {
    const mx0 = (sx + target.x) / 2 + r(-70, 70), my0 = (sy + target.y) / 2 + r(-70, 70);
    const at = (t) => [
      (1 - t) * (1 - t) * sx + 2 * (1 - t) * t * mx0 + t * t * target.x,
      (1 - t) * (1 - t) * sy + 2 * (1 - t) * t * my0 + t * t * target.y,
    ];
    let t = 0;
    while (t < 1 && !inside(...at(t))) t += 0.005;
    const tEnd = Math.max(0.2, t - r(0.04, 0.16));
    // кривая до tEnd как отдельная квадратичная (деление де Кастельжо)
    const c1 = [sx + (mx0 - sx) * tEnd, sy + (my0 - sy) * tEnd];
    const [ex, ey] = at(tEnd);
    add(`<path d="M${sx} ${sy} Q${c1[0]} ${c1[1]} ${ex} ${ey}" fill="none" stroke="${C.acc}" stroke-width="${r(2, 4)}" filter="url(#print)"/>`);
    for (let k = 0; k < 5; k++) add(`<line x1="${ex}" y1="${ey}" x2="${ex + r(-16, 16)}" y2="${ey + r(-16, 16)}" stroke="${C.acc}" stroke-width="1.4"/>`);
  });
}

function variantC() {
  // большой глаз справа, радужка из колец-обрывков интерфейса
  const cx = 1180, cy = 450, R = 560, pupil = 150;
  add(`<circle cx="${cx}" cy="${cy}" r="${R}" fill="url(#dots)" opacity="0.18" filter="url(#print)"/>`);
  const rings = 26;
  for (let i = 0; i < rings; i++) {
    const t = i / (rings - 1);
    const rr = pupil + (R - pupil) * t;
    const chaos = t; // внешние кольца хаотичнее
    const step = r(26, 46);
    const n = Math.floor((2 * Math.PI * rr) / step);
    let g = `<g filter="url(#print)">`;
    for (let k = 0; k < n; k++) {
      if (rnd() < 0.12 + chaos * 0.25) continue;
      const a = (k / n) * Math.PI * 2 + r(-0.02, 0.02) * chaos * 6;
      const rad = rr + r(-8, 8) * chaos;
      const px = cx + Math.cos(a) * rad, py = cy + Math.sin(a) * rad;
      const rot = (a * 180) / Math.PI + 90 + r(-25, 25) * chaos;
      const kind = rnd();
      const col = rnd() < 0.08 ? C.ink : rnd() < 0.3 ? C.hot : C.acc;
      const s = r(0.7, 1.3) * (10 + t * 10);
      let shape;
      if (kind < 0.3) shape = `<rect x="${-s}" y="${-s * 0.35}" width="${s * 2}" height="${s * 0.7}" rx="${s * 0.35}" fill="${col}"/>`; // кнопка
      else if (kind < 0.55) shape = `<rect x="${-s}" y="${-s * 0.7}" width="${s * 2}" height="${s * 1.4}" fill="none" stroke="${col}" stroke-width="2"/>`; // карточка
      else if (kind < 0.75) shape = `<g fill="none" stroke="${col}" stroke-width="2"><rect x="${-s}" y="${-s * 0.7}" width="${s * 2}" height="${s * 1.4}"/><line x1="${-s}" y1="${s * 0.7}" x2="${s}" y2="${-s * 0.7}"/></g>`; // рамка фото
      else shape = `<rect x="${-s * 1.3}" y="${-2}" width="${s * 2.6}" height="4" fill="${col}"/>`; // полоса
      g += `<g transform="translate(${px.toFixed(1)} ${py.toFixed(1)}) rotate(${rot.toFixed(1)})" opacity="${r(0.55, 1).toFixed(2)}">${shape}</g>`;
    }
    add(g + `</g>`);
  }
  add(`<circle cx="${cx}" cy="${cy}" r="${pupil - 10}" fill="${C.bg}"/>`);
  add(`<circle cx="${cx - 30}" cy="${cy - 40}" r="9" fill="none" stroke="${C.hot}" stroke-width="2"/>`);
  // рваная кромка
  add(`<circle cx="${cx}" cy="${cy}" r="${R + 14}" fill="none" stroke="${C.acc}" stroke-width="10" stroke-dasharray="40 14 8 22" filter="url(#print)" opacity="0.7"/>`);
}

defs();
add(`<rect width="${W}" height="${H}" fill="${C.bg}"/>`);
({ a: variantA, b: variantB, c: variantC })[window.VARIANT]();
add(`<rect width="${W}" height="${H}" filter="url(#grain)"/>`);
document.body.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${svg.join('')}</svg>`;
