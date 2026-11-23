// Три сторис 1080×1920 по сценарию social/stories/script.md. window.STORY = 1 | 2 | 3.
const W = 1080, H = 1920;
const C = { bg: '#0A0A0A', acc: '#9E2E31', hot: '#C14649', ink: '#FAFAFA', mute: '#A0A0A0', paper: '#E8E3DA', paper2: '#D9D3C8' };
const REF = '../../../visuals/references/';
let seed = 42;
const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const r = (a, b) => a + rnd() * (b - a);

const defs = `<defs>
  <filter id="grain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="3"/>
    <feColorMatrix type="saturate" values="0"/>
    <feComponentTransfer><feFuncA type="table" tableValues="0 0.06"/></feComponentTransfer>
  </filter>
  <filter id="paper" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="0.02" numOctaves="3" seed="8" result="edge"/>
    <feDisplacementMap in="SourceGraphic" in2="edge" scale="4" result="d"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.6" numOctaves="2" seed="4" result="fib"/>
    <feColorMatrix in="fib" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -0.35 1.05" result="spots"/>
    <feComposite in="d" in2="spots" operator="in"/>
    <feDropShadow dx="7" dy="10" stdDeviation="7" flood-color="#000" flood-opacity="0.75"/>
  </filter>
  <filter id="ink" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="1.3" numOctaves="1" seed="5" result="s"/>
    <feComponentTransfer in="s" result="m"><feFuncA type="discrete" tableValues="1 1 0 1 1 1 0 1 1"/></feComponentTransfer>
    <feComposite in="SourceGraphic" in2="m" operator="in" result="c"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.025" numOctaves="2" seed="11" result="t"/>
    <feDisplacementMap in="c" in2="t" scale="6"/>
  </filter>
  <filter id="shadow"><feDropShadow dx="10" dy="16" stdDeviation="12" flood-color="#000" flood-opacity="0.8"/></filter>
  <pattern id="ht" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(18)">
    <circle cx="3" cy="3" r="1.25" fill="#1a1a1a" opacity="0.55"/>
  </pattern>
  <clipPath id="lidOpen"><path d="M300 690 C420 410 880 360 1105 765 C900 840 460 850 300 690 Z"/></clipPath>
</defs>`;

function sheet(x, y, s, rot, op, big) {
  const w = 210 * s, h = 190 * s;
  let g = `<g transform="translate(${x} ${y}) rotate(${rot})" opacity="${op}">`;
  g += `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" fill="${big ? C.paper : C.paper2}" filter="url(#paper)"/>`;
  g += `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h * 0.16}" fill="${C.acc}" filter="url(#ink)"/>`;
  for (let k = 0; k < 9; k++) g += `<circle cx="${-w / 2 + (k + 0.5) * (w / 9)}" cy="${-h / 2 + h * 0.06}" r="${Math.max(1.2, w * 0.012)}" fill="${C.bg}"/>`;
  const gx = -w / 2 + w * 0.07, gy = -h / 2 + h * 0.24, cw = (w * 0.86) / 7, ch = (h * 0.7) / 5;
  for (let row = 0; row < 5; row++) for (let col = 0; col < 7; col++) {
    g += `<rect x="${gx + col * cw + 1}" y="${gy + row * ch + 1}" width="${cw - 2}" height="${ch - 2}" fill="none" stroke="#2a2a2a" stroke-width="${Math.max(0.5, s)}" opacity="0.55"/>`;
    if (rnd() < 0.55) g += `<path d="M${gx + col * cw + cw * 0.2} ${gy + row * ch + ch * 0.2} L${gx + col * cw + cw * 0.8} ${gy + row * ch + ch * 0.8} M${gx + col * cw + cw * 0.8} ${gy + row * ch + ch * 0.2} L${gx + col * cw + cw * 0.2} ${gy + row * ch + ch * 0.8}" stroke="${C.acc}" stroke-width="${Math.max(0.8, 2.2 * s)}" filter="url(#ink)"/>`;
  }
  g += `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" fill="url(#ht)" opacity="0.35"/>`;
  return g + `</g>`;
}

function fullEye(cx, cy, width) {
  const k = width / 1254, ox = 700, oy = 615, d = 520;
  return `<g transform="translate(${cx - ox * k} ${cy - oy * k}) scale(${k})">
    <path d="M300 690 C420 410 880 360 1105 765 C900 840 460 850 300 690 Z" fill="${C.bg}"/>
    <g clip-path="url(#lidOpen)"><image href="${REF}eye-iris-alpha.png" x="${ox - d / 2}" y="${oy - d / 2}" width="${d}" height="${d}"/></g>
    <image href="${REF}eye-lids-alpha.png" x="0" y="0" width="1254" height="1254"/>
  </g>`;
}

const css = `
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: ${W}px; height: ${H}px; background: ${C.bg}; overflow: hidden; }
  .stage { position: relative; width: ${W}px; height: ${H}px; color: ${C.ink}; font-family: Inter, sans-serif; }
  svg.art { position: absolute; inset: 0; }
  .label { position: absolute; left: 88px; top: 270px; font-family: "Geist Mono", monospace; font-size: 26px; letter-spacing: .16em; text-transform: uppercase; color: ${C.hot}; }
  h1 { font-family: Unbounded, sans-serif; font-weight: 600; letter-spacing: -.02em; line-height: 1.08; }
  .mono { font-family: "Geist Mono", monospace; }
`;

function story1() {
  let art = '';
  // спираль листов уходит в низ кадра и закручивается в тёмный центр
  const cx = 560, cy = 1340, n = 24;
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1);
    const ang = 3.6 + t * 6.4;
    const dist = 520 * Math.pow(1 - t, 1.1) + 60;
    const x = cx + Math.cos(ang) * dist * 0.95, y = cy + Math.sin(ang) * dist * 0.72;
    const s = 1.05 * (1 - t) + 0.16;
    art += sheet(x, y, s, (ang * 180) / Math.PI + 90 + r(-10, 10), (0.35 + 0.65 * (1 - t * 0.7)).toFixed(2), i < 4);
  }
  return {
    art,
    html: `<div class="label">SMR · журнал</div>
      <div style="position:absolute;left:88px;top:340px;width:904px">
        <h1 style="font-size:88px">Я делал<br>сайт-портфолио<br><span style="color:${C.hot}">4 месяца</span></h1>
        <p style="margin-top:28px;font-size:44px;font-weight:500">и это моя главная ошибка</p>
      </div>`,
  };
}

function story2() {
  const items = [
    'Одна цель - и она должна приносить выгоду',
    'Сначала бриф и тексты, потом дизайн',
    'Безопасность - не «потом как\u2011нибудь»',
  ];
  const list = items.map((t, i) => `<div style="display:grid;grid-template-columns:96px 1fr;padding:30px 0;border-bottom:1px solid #262626">
      <span class="mono" style="color:${C.hot};font-size:30px;padding-top:8px">0${i + 1}</span>
      <span style="font-size:44px;line-height:1.25;font-weight:500">${t}</span></div>`).join('');
  // три страницы PDF веером
  const pages = [3, 2, 1].map((n, i) => {
    const rot = [-9, 4, -2][i], x = [180, 480, 330][i], y = [1060, 1040, 1080][i];
    return `<g transform="translate(${x} ${y}) rotate(${rot})" filter="url(#shadow)">
      <image href="pdf-page-${n}.png" x="0" y="0" width="340" height="481"/>
      ${n === 1 ? `<rect x="0" y="0" width="340" height="481" fill="none" stroke="${C.acc}" stroke-width="5"/>` : ''}</g>`;
  }).join('');
  return {
    art: pages,
    html: `<div class="label">Что я понял</div>
      <div style="position:absolute;left:88px;top:330px;width:904px;border-top:1px solid #262626">${list}</div>
      <p style="position:absolute;left:88px;top:${330 + 3 * 160 + 40}px;width:904px;font-size:34px;line-height:1.4;color:${C.mute}">На своём опыте собрал набор для сайта: <span style="color:${C.ink}">инструменты, референсы и пакет контекста для агента</span></p>`,
  };
}

function story3() {
  return {
    art: fullEye(560, 560, 900),
    html: `<div class="label">SMR · журнал</div>
      <h1 style="position:absolute;left:88px;top:860px;width:904px;font-size:84px">Статья<br>и PDF-набор -<br><span style="color:${C.hot}">в журнале</span></h1>
      <p class="mono" style="position:absolute;left:88px;top:1190px;font-size:34px;letter-spacing:.04em;color:${C.ink}">ai.bysmr.uz/portfolio</p>
      <div style="position:absolute;left:0;right:0;top:1380px;text-align:center">
        <p class="mono" style="font-size:28px;letter-spacing:.14em;text-transform:uppercase;color:${C.hot}">жми на ссылку</p>
        <svg width="60" height="120" viewBox="0 0 60 120" style="margin-top:18px"><path d="M30 0 V104 M8 82 L30 108 L52 82" fill="none" stroke="${C.hot}" stroke-width="6"/></svg>
      </div>`,
  };
}

const s = { 1: story1, 2: story2, 3: story3 }[window.STORY]();
document.head.insertAdjacentHTML('beforeend', `<style>${css}</style>`);
document.body.innerHTML = `<div class="stage">
  <svg class="art" xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${defs}${s.art}</svg>
  ${s.html}
  <svg class="art" style="pointer-events:none" width="${W}" height="${H}">${defs}<rect width="${W}" height="${H}" filter="url(#grain)"/></svg>
</div>`;
