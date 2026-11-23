// Обложки v2: «Вырезка», «Четыре месяца», «Одна линия». Бумажный коллаж кодом + настоящий глаз SMR.
const W = 1600, H = 900;
const C = { bg: '#0A0A0A', acc: '#9E2E31', hot: '#C14649', ink: '#FAFAFA', paper: '#E8E3DA', paper2: '#D9D3C8' };
let seed = 42;
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const r = (a, b) => a + rnd() * (b - a);
const out = [];
const add = (s) => out.push(s);
const EYE = '../references/eye-iris.png';
const LIDS = '../references/eye-lids-alpha.png';
const IRIS = '../references/eye-iris-alpha.png';

add(`<defs>
  <filter id="grain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="3"/>
    <feColorMatrix type="saturate" values="0"/>
    <feComponentTransfer><feFuncA type="table" tableValues="0 0.06"/></feComponentTransfer>
  </filter>
  <!-- бумага: пятна, неровная печать -->
  <filter id="paper" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="0.02" numOctaves="3" seed="8" result="edge"/>
    <feDisplacementMap in="SourceGraphic" in2="edge" scale="4" result="d"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.6" numOctaves="2" seed="4" result="fib"/>
    <feColorMatrix in="fib" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -0.35 1.05" result="spots"/>
    <feComposite in="d" in2="spots" operator="in" result="p"/>
    <feDropShadow dx="7" dy="10" stdDeviation="7" flood-color="#000" flood-opacity="0.75"/>
  </filter>
  <!-- рваная печать для красного -->
  <filter id="ink" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="1.3" numOctaves="1" seed="5" result="s"/>
    <feComponentTransfer in="s" result="m"><feFuncA type="discrete" tableValues="1 1 0 1 1 1 0 1 1"/></feComponentTransfer>
    <feComposite in="SourceGraphic" in2="m" operator="in" result="c"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.025" numOctaves="2" seed="11" result="t"/>
    <feDisplacementMap in="c" in2="t" scale="6"/>
  </filter>
  <filter id="whiteKey" color-interpolation-filters="sRGB">
    <feColorMatrix type="matrix" values="0.80 0 0 0 0  0.22 0 0 0 0  0.24 0 0 0 0  0 -1.25 0 0 1.12"/>
  </filter>
  <clipPath id="lidOpen"><path d="M300 690 C420 410 880 360 1105 765 C900 840 460 850 300 690 Z"/></clipPath>
  <filter id="eyeTone" color-interpolation-filters="sRGB">
    <feColorMatrix type="matrix" values="0.80 0 0 0 0  0.22 0 0 0 0  0.24 0 0 0 0  0 0 0 1 0"/>
  </filter>
  <pattern id="ht" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(18)">
    <circle cx="3" cy="3" r="1.25" fill="#1a1a1a" opacity="0.55"/>
  </pattern>
  <pattern id="htRed" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(-12)">
    <circle cx="3" cy="3" r="1.7" fill="${C.acc}"/>
  </pattern>
  <pattern id="htLine" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <line x1="0" y1="0" x2="0" y2="5" stroke="#1a1a1a" stroke-width="1" opacity="0.35"/>
  </pattern>
</defs>`);
add(`<rect width="${W}" height="${H}" fill="${C.bg}"/>`);

const eye = (cx, cy, d, op = 1) =>
  `<image href="${EYE}" x="${cx - d / 2}" y="${cy - d / 2}" width="${d}" height="${d}" filter="url(#eyeTone)" opacity="${op}"/>`;


// Полный фирменный глаз: веки с ресницами + радужка, обрезанная разрезом век.
// Координаты в системе картинки век 1254×1254, центр разреза ~(700, 615).
function fullEye(cx, cy, width) {
  const k = width / 1254;
  const ox = 700, oy = 615, d = 520;
  return `<g transform="translate(${cx - ox * k} ${cy - oy * k}) scale(${k})">
    <path d="M300 690 C420 410 880 360 1105 765 C900 840 460 850 300 690 Z" fill="${C.bg}"/>
    <g clip-path="url(#lidOpen)"><image href="${IRIS}" x="${ox - d / 2}" y="${oy - d / 2}" width="${d}" height="${d}"/></g>
    <image href="${LIDS}" x="0" y="0" width="1254" height="1254"/>
  </g>`;
}

// Силуэт «по пояс» без лица: голова-овал + плечи. crop — где обрезано снизу (0..1).
function bust(w, h, crop = 1, wide = 1) {
  const hw = w / 2, headR = w * 0.2;
  const hy = h * 0.24;
  const sh = h * 0.5; // линия плеч
  const bottom = h * crop;
  const sw = hw * wide;
  return `M${hw - headR} ${hy}
    a${headR} ${headR * 1.15} 0 1 1 ${headR * 2} 0
    c0 ${headR * 0.7} -${headR * 0.25} ${headR * 1.05} -${headR * 0.45} ${headR * 1.3}
    C${hw + headR * 1.3} ${sh - h * 0.06} ${hw + sw} ${sh} ${hw + sw} ${Math.min(sh + h * 0.12, bottom)}
    L${hw + sw} ${bottom} L${hw - sw} ${bottom} L${hw - sw} ${Math.min(sh + h * 0.12, bottom)}
    C${hw - sw} ${sh} ${hw - headR * 1.3} ${sh - h * 0.06} ${hw - headR * 0.55} ${hy + headR * 1.3}
    c-${headR * 0.2} -${headR * 0.25} -${headR * 0.45} -${headR * 0.6} -${headR * 0.45} -${headR * 1.3} Z`;
}

function scissors(x, y, s, rot, open = 22) {
  const blade = (ang) => `<g transform="rotate(${ang})">
      <path d="M0 -14 L${230 * s} -3 Q${246 * s} 0 ${230 * s} 3 L0 14 Z" fill="#cfcac2"/>
      <path d="M0 -14 L${230 * s} -3 Q${246 * s} 0 ${230 * s} 3 L0 14 Z" fill="url(#htLine)"/>
      <ellipse cx="${-62 * s}" cy="0" rx="${44 * s}" ry="${26 * s}" fill="none" stroke="${C.acc}" stroke-width="${16 * s}" filter="url(#ink)" transform="translate(${-8 * s} 0)"/>
    </g>`;
  return `<g transform="translate(${x} ${y}) rotate(${rot})">${blade(-open / 2)}${blade(open / 2)}
    <circle r="${9 * s}" fill="#222" stroke="${C.ink}" stroke-width="2"/></g>`;
}

function variantCut() {
  // большой лист бумаги, из которого вырезан силуэт (дыра)
  const px = 560, py = 120, pw = 640, ph = 700;
  const bw = 300, bh = 420, bx = px + 200, by = py + 150;
  add(`<g transform="rotate(-6 ${px + pw / 2} ${py + ph / 2})">
    <mask id="hole"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#fff"/>
      <path transform="translate(${bx} ${by})" d="${bust(bw, bh, 1)}" fill="#000"/></mask>
    <g filter="url(#paper)"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="${C.paper}" mask="url(#hole)"/></g>
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="url(#ht)" mask="url(#hole)" opacity="0.5"/>
    <path transform="translate(${bx} ${by})" d="${bust(bw, bh, 1)}" fill="none" stroke="${C.acc}" stroke-width="3" stroke-dasharray="14 9" filter="url(#ink)"/>
    ${'' /* сквозь дыру виден глаз */}
  </g>`);
  // глаз в дыре силуэта (под листом не виден — рисуем до листа нельзя, поэтому маской по силуэту)
  const ecx = bx + bw / 2 - 10, ecy = by + bh * 0.42;
  out.splice(out.length - 1, 0, `<clipPath id="bustClip"><path transform="translate(${bx} ${by})" d="${bust(bw, bh, 1)}"/></clipPath><g transform="rotate(-6 ${px + pw / 2} ${py + ph / 2})"><g clip-path="url(#bustClip)">${eye(ecx, ecy, 330)}</g></g>`);

  // обрезки: те же силуэты, чуть разные
  const cuts = [
    { x: 1180, y: 470, s: 0.55, rot: 14, crop: 0.72, wide: 1.0, f: C.paper },
    { x: 1290, y: 600, s: 0.48, rot: -22, crop: 1, wide: 1.25, f: C.paper2 },
    { x: 1080, y: 640, s: 0.5, rot: 38, crop: 0.6, wide: 0.9, f: 'url(#htRed)' },
    { x: 1360, y: 400, s: 0.42, rot: -8, crop: 0.85, wide: 1.1, f: C.paper },
    { x: 1230, y: 720, s: 0.45, rot: 72, crop: 1, wide: 0.8, f: C.paper2 },
    { x: 1440, y: 650, s: 0.4, rot: 25, crop: 0.55, wide: 1.3, f: C.paper },
    { x: 1500, y: 470, s: 0.37, rot: -40, crop: 0.9, wide: 1.0, f: 'url(#htRed)' },
  ];
  cuts.forEach((c) => {
    add(`<g transform="translate(${c.x} ${c.y}) rotate(${c.rot}) scale(${c.s})">
      <path d="${bust(bw, bh, c.crop, c.wide)}" fill="${c.f}" filter="url(#paper)" transform="translate(${-bw / 2} ${-bh / 2})"/>
      <path d="${bust(bw, bh, c.crop, c.wide)}" fill="url(#ht)" opacity="0.45" transform="translate(${-bw / 2} ${-bh / 2})"/></g>`);
  });
  // стружка обрезков
  for (let i = 0; i < 26; i++) {
    const x = r(1050, 1560), y = r(380, 860), l = r(10, 40);
    add(`<path d="M${x} ${y} q${l / 2} ${r(-12, 12)} ${l} ${r(-4, 4)}" stroke="${rnd() < 0.3 ? C.acc : C.paper2}" stroke-width="${r(2, 5)}" fill="none" filter="url(#ink)"/>`);
  }
  add(scissors(560, 640, 1.15, -38, 26));
}

function variantMonths() {
  const cx = 1130, cy = 450;
  // листы календаря закручены спиралью к глазу
  const sheets = 26;
  for (let i = 0; i < sheets; i++) {
    const t = i / (sheets - 1); // 0 — далеко, 1 — у глаза
    const ang = 2.75 + t * 6.6;
    const dist = 470 * Math.pow(1 - t, 1.1) + 360;
    const x = cx + Math.cos(ang) * dist, y = cy + Math.sin(ang) * dist * 0.62;
    const s = 1.15 * (1 - t) + 0.18;
    const w = 210 * s, h = 190 * s;
    const rot = (ang * 180) / Math.PI + 90 + r(-12, 12);
    const big = i < 4; // четыре крупных месяца
    let g = `<g transform="translate(${x} ${y}) rotate(${rot})" opacity="${(0.35 + 0.65 * (1 - t * 0.6)).toFixed(2)}">`;
    g += `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" fill="${big ? C.paper : C.paper2}" filter="url(#paper)"/>`;
    g += `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h * 0.16}" fill="${C.acc}" filter="url(#ink)"/>`;
    // рваный верх
    for (let k = 0; k < 9; k++) g += `<circle cx="${-w / 2 + (k + 0.5) * (w / 9)}" cy="${-h / 2 + h * 0.06}" r="${Math.max(1.2, w * 0.012)}" fill="${C.bg}"/>`;
    // сетка дней без цифр
    const gx = -w / 2 + w * 0.07, gy = -h / 2 + h * 0.24, cw = (w * 0.86) / 7, ch = (h * 0.7) / 5;
    for (let row = 0; row < 5; row++) for (let col = 0; col < 7; col++) {
      g += `<rect x="${gx + col * cw + 1}" y="${gy + row * ch + 1}" width="${cw - 2}" height="${ch - 2}" fill="none" stroke="#2a2a2a" stroke-width="${Math.max(0.5, s)}" opacity="0.55"/>`;
      if (rnd() < 0.55) g += `<path d="M${gx + col * cw + cw * 0.2} ${gy + row * ch + ch * 0.2} L${gx + col * cw + cw * 0.8} ${gy + row * ch + ch * 0.8} M${gx + col * cw + cw * 0.8} ${gy + row * ch + ch * 0.2} L${gx + col * cw + cw * 0.2} ${gy + row * ch + ch * 0.8}" stroke="${C.acc}" stroke-width="${Math.max(0.8, 2.2 * s)}" filter="url(#ink)"/>`;
    }
    g += `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" fill="url(#ht)" opacity="0.35"/>`;
    add(g + `</g>`);
  }
  add(fullEye(cx, cy, 640));
}

function variantLine() {
  const cx = 1250, cy = 450;
  // клубок путей
  for (let i = 0; i < 260; i++) {
    const ca = r(0, Math.PI * 2), cr = Math.sqrt(rnd()) * 300; let x = 820 + Math.cos(ca) * cr * 1.15, y = 450 + Math.sin(ca) * cr;
    let d = `M${x.toFixed(0)} ${y.toFixed(0)}`;
    let a = r(0, Math.PI * 2);
    const steps = Math.floor(r(4, 9));
    for (let k = 0; k < steps; k++) {
      a += r(-1.6, 1.6);
      const len = r(30, 120);
      let nx = x + Math.cos(a) * len, ny = y + Math.sin(a) * len;
      const dd = Math.hypot((nx - 820) / 1.15, ny - 450); if (dd > 330) { nx = 820 + (nx - 820) * 330 / dd; ny = 450 + (ny - 450) * 330 / dd; a += Math.PI * 0.8; }
      d += ` Q${(x + r(-60, 60)).toFixed(0)} ${(y + r(-60, 60)).toFixed(0)} ${nx.toFixed(0)} ${ny.toFixed(0)}`;
      x = nx; y = ny;
    }
    const red = rnd() < 0.06;
    add(`<path d="${d}" fill="none" stroke="${red ? C.acc : C.ink}" stroke-width="${r(0.5, red ? 2 : 1.4).toFixed(2)}" opacity="${r(0.12, red ? 0.7 : 0.45).toFixed(2)}"/>`);
  }
  // одна линия: от левого края сквозь клубок в глаз
  add(`<path d="M0 ${cy + 40} L${cx - 150} ${cy}" stroke="${C.acc}" stroke-width="16" filter="url(#ink)"/>`);
  add(`<path d="M0 ${cy + 40} L${cx - 150} ${cy}" stroke="${C.hot}" stroke-width="3" opacity="0.8"/>`);
  add(eye(cx, cy, 330));
}

({ cut: variantCut, months: variantMonths, line: variantLine })[window.VARIANT]();
add(`<rect width="${W}" height="${H}" filter="url(#grain)"/>`);
document.body.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${out.join('')}</svg>`;
