#!/usr/bin/env python3
"""Пишет index.html и compositions/*.html — анимированная версия одобренной карусели.

1080×1920, 30 fps. Текст держится в полосе 168–1330 px (интерфейс Reels),
ниже — только прогресс серии. Тексты — те же, что на одобренных слайдах.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
W, H = 1080, 1920
TOP = 200  # верх полосы контента

FONTS = """
@font-face{font-family:"Unbounded";src:url('assets/fonts/Unbounded-cyrillic.woff2') format('woff2');font-weight:200 900;unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116}
@font-face{font-family:"Unbounded";src:url('assets/fonts/Unbounded-latin.woff2') format('woff2');font-weight:200 900;unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}
@font-face{font-family:"SMR Inter";src:url('assets/fonts/Inter-cyrillic.woff2') format('woff2');font-weight:100 900;unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116}
@font-face{font-family:"SMR Inter";src:url('assets/fonts/Inter-latin.woff2') format('woff2');font-weight:100 900;unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}
@font-face{font-family:"Geist Mono";src:url('assets/fonts/GeistMono-Variable.woff2') format('woff2');font-weight:100 900}
"""

BASE = """
#root{position:absolute;inset:0;background:#0A0A0A;color:#FAFAFA;font-family:"SMR Inter",sans-serif;overflow:hidden}
.k{position:absolute;left:72px;font:400 28px "Geist Mono",monospace;letter-spacing:.14em;text-transform:uppercase;color:#C14649}
.bar{position:absolute;left:72px;width:72px;height:5px;background:#9E2E31}
.h{position:absolute;left:72px;right:72px;font:700 62px/1.14 "Unbounded",sans-serif;letter-spacing:-.025em}
.p{position:absolute;left:72px;right:72px;font:400 40px/1.42 "SMR Inter",sans-serif;color:#DEDEDE}
.cam{position:absolute;inset:0;transform-origin:50% 38%}
.oct{display:inline-block;width:24px;height:24px;background:#9E2E31;flex:none;
 clip-path:polygon(30% 0,70% 0,100% 30%,100% 70%,70% 100%,30% 100%,0 70%,0 30%)}
"""

PRINT = ('<filter id="{id}" x="-5%" y="-5%" width="110%" height="110%">'
         '<feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="7" result="n"/>'
         '<feDisplacementMap in="SourceGraphic" in2="n" scale="2.2"/></filter>')

SCENES = []  # (id, duration, body_html, css, js)


def scene(sid, dur, css, body, js):
    SCENES.append((sid, dur, css, body, js))


def kicker(sid, y, text):
    return (f'<div id="{sid}-bar" class="bar" style="top:{y}px"></div>'
            f'<div id="{sid}-k" class="k" style="top:{y+26}px">{text}</div>')


# ---------------------------------------------------------------- 1 обложка
scene("s1", 4.5, """
#s1-art{position:absolute;left:0;top:0;width:1080px;height:1180px;overflow:hidden}
#s1-img{position:absolute;inset:0;background:url('assets/cover-v2.webp') 70% center/cover no-repeat}
#s1-fade{position:absolute;inset:0;background:linear-gradient(180deg,#0A0A0A 0%,rgba(10,10,10,.2) 14%,rgba(10,10,10,0) 40%,rgba(10,10,10,.6) 72%,#0A0A0A 100%)}
#s1-t{position:absolute;left:72px;right:72px;top:860px;font:800 84px/1.1 "Unbounded",sans-serif;letter-spacing:-.03em}
""", f"""
<div id="s1-art" data-layout-ignore><div id="s1-img"></div><div id="s1-fade"></div></div>
{kicker("s1", 760, "AI · Конкуренты")}
<div id="s1-t">Я собрал AI&#8209;агента, который за день изучает конкурентов</div>
""", """
tl.fromTo("#s1-img",{scale:1.0},{scale:1.09,duration:4.5,ease:"none"},0);
tl.fromTo("#s1-bar",{scaleX:0,transformOrigin:"left center"},{scaleX:1,duration:.5,ease:"power3.out"},.2);
tl.fromTo("#s1-k",{opacity:0,x:-16},{opacity:1,x:0,duration:.45,ease:"power3.out"},.35);
""")

# ---------------------------------------------------------------- 2 цифры + стена
def wall_svg():
    cols, sx, sy, w, h = 55, 17.02, 27, 11, 19
    rects = []
    for i in range(548):
        r, c = divmod(i, cols)
        rects.append(f'<rect class="s2-m s2-r{r}" x="{round(c*sx,2)}" y="{r*sy}" width="{w}" height="{h}" rx="1.5" fill="#2A2A2A"/>')
    return ('<svg width="936" height="275" viewBox="0 0 936 275" xmlns="http://www.w3.org/2000/svg">'
            f'<defs>{PRINT.format(id="s2-print")}</defs><g filter="url(#s2-print)">{"".join(rects)}</g>'
            '<rect id="s2-scan" x="-6" y="-4" width="948" height="27" fill="none" stroke="#C14649" stroke-width="3"/></svg>')

scene("s2", 7.5, """
.s2-n{position:absolute;left:72px;right:72px;height:150px;display:flex;align-items:center;gap:34px;border-bottom:1px solid #262626}
.s2-n b{font:800 116px/1 "Unbounded",sans-serif;letter-spacing:-.04em;min-width:450px;white-space:nowrap}
.s2-n span{font:400 36px/1.3 "SMR Inter",sans-serif;color:#DEDEDE}
#s2-cap{position:absolute;left:72px;right:72px;top:792px;display:flex;justify-content:space-between;
 font:400 28px "Geist Mono",monospace;letter-spacing:.06em;text-transform:uppercase;color:#A0A0A0}
#s2-cap b{color:#C14649;font-weight:400}
#s2-wall{position:absolute;left:72px;top:846px}
#s2-punch{position:absolute;left:72px;right:72px;top:1196px;display:flex;align-items:center;gap:24px;font:600 44px/1.3 "SMR Inter",sans-serif}
""", f"""
<div id="s2-a" class="s2-n" style="top:{TOP}px"><b id="s2-v1">0</b><span>рекламных объявлений</span></div>
<div id="s2-b" class="s2-n" style="top:{TOP+176}px"><b id="s2-v2">0</b><span>публикаций в инсте за май–октябрь</span></div>
<div id="s2-c" class="s2-n" style="top:{TOP+352}px"><b id="s2-v3">0</b><span>комментариев</span></div>
<div id="s2-cap"><span>548 объявлений - 548 меток</span><b>разбор идёт</b></div>
<div id="s2-wall" data-layout-ignore>{wall_svg()}</div>
<div id="s2-punch"><i class="oct"></i>Один рабочий день. Да, ужас.</div>
""", """
const fmt = (n) => { n = Math.round(n); return n >= 1000 ? Math.floor(n/1000) + "\\u00a0" + String(n%1000).padStart(3,"0") : String(n); };
[["#s2-v1",548,0],["#s2-v2",1825,.35],["#s2-v3",1476,.7]].forEach(([sel,to,at]) => {
  const o = {v:0}; const el = document.querySelector(sel);
  tl.fromTo(o,{v:0},{v:to,duration:1.3,ease:"power2.out",onUpdate:()=>{el.textContent=fmt(o.v);}},at);
});
tl.fromTo(["#s2-a","#s2-b","#s2-c"],{opacity:0,y:24},{opacity:1,y:0,duration:.4,stagger:.35,ease:"power3.out"},0);
tl.fromTo("#s2-cap",{opacity:0},{opacity:1,duration:.3},1.5);
tl.fromTo(".s2-m",{opacity:0},{opacity:1,duration:.02,stagger:{each:.0018,from:"start"}},1.5);
for (let r = 0; r < 10; r++) {
  tl.to(".s2-r"+r,{attr:{fill:"#8A8A8A"},duration:.15},2.7 + r*.26);
}
tl.fromTo("#s2-scan",{attr:{y:-4},opacity:0},{opacity:1,duration:.1},2.6);
tl.to("#s2-scan",{attr:{y:9*27-4},duration:9*.26,ease:"none"},2.7);
tl.to(".s2-r9",{attr:{fill:"#C14649"},duration:.2},2.7+9*.26+.1);
tl.fromTo("#s2-punch",{opacity:0,y:20},{opacity:1,y:0,duration:.4,ease:"power3.out"},5.3);
""")

# ---------------------------------------------------------------- 3 рынок + прицел
def market_svg():
    out = []
    w, h, gx = 118, 136, 18
    for r in range(2):
        for c in range(7):
            x = c * (w + gx); y = r * (h + 22) + (14 if c % 2 else 0)
            hot = (r, c) == (1, 4)
            out.append(f'<g class="s3-card" id="s3-c{r}{c}"><g transform="translate({x},{y})">'
                       f'<rect width="{w}" height="{h}" rx="10" fill="#111111" stroke="#262626" stroke-width="1.5"/>'
                       f'<rect class="{"s3-hotimg" if hot else ""}" x="10" y="10" width="{w-20}" height="78" rx="5" fill="url(#s3-dots)"/>'
                       f'<rect x="10" y="100" width="{w-34}" height="7" rx="3.5" fill="#3A3A3A"/>'
                       f'<rect x="10" y="114" width="{w-60}" height="7" rx="3.5" fill="#2A2A2A"/></g></g>')
    tx, ty = 4 * (w + gx) + w / 2, (h + 22) + h / 2
    ret = (f'<g transform="translate({tx},{ty})"><g id="s3-ret" fill="none" stroke="#C14649" stroke-width="3">'
           '<circle r="90"/><circle r="56" stroke-width="1.5" opacity=".7"/>'
           '<line x1="-118" y1="0" x2="-66" y2="0"/><line x1="66" y1="0" x2="118" y2="0"/>'
           '<line x1="0" y1="-118" x2="0" y2="-66"/><line x1="0" y1="66" x2="0" y2="118"/></g></g>')
    hot = (f'<rect id="s3-hot" x="{4*(w+gx)}" y="{h+22}" width="{w}" height="{h}" rx="10" fill="none" stroke="#C14649" stroke-width="3" opacity="0"/>'
           f'<rect id="s3-hotfill" x="{4*(w+gx)+10}" y="{h+22+10}" width="{w-20}" height="78" rx="5" fill="url(#s3-dotshot)" opacity="0"/>')
    return ('<svg width="956" height="352" viewBox="-10 -10 956 352" xmlns="http://www.w3.org/2000/svg"><defs>'
            + PRINT.format(id="s3-print") +
            '<pattern id="s3-dots" width="7" height="7" patternUnits="userSpaceOnUse"><circle cx="3.5" cy="3.5" r="1.6" fill="#3A3A3A"/></pattern>'
            '<pattern id="s3-dotshot" width="7" height="7" patternUnits="userSpaceOnUse"><rect width="7" height="7" fill="#2a1213"/><circle cx="3.5" cy="3.5" r="2.2" fill="#9E2E31"/></pattern>'
            '</defs><g filter="url(#s3-print)">' + "".join(out) + hot + ret + '</g></svg>')

scene("s3", 7.5, """
#s3-field{position:absolute;left:62px;top:930px}
""", f"""
{kicker("s3", TOP, "Зачем мне свой агент")}
<div id="s3-h" class="h" style="top:{TOP+78}px">Я таргетолог. Перед рекламой мне нужно понять рынок</div>
<div id="s3-p1" class="p" style="top:{TOP+330}px">Что делают конкуренты, что снимают, какие сейчас тренды и на кого вообще целиться.</div>
<div id="s3-p2" class="p" style="top:{TOP+500}px">Без этого стратегия строится на ощущениях. А ощущения - так себе аргумент, когда речь про бюджет клиента.</div>
<div id="s3-field" data-layout-ignore>{market_svg()}</div>
""", """
tl.fromTo("#s3-bar",{scaleX:0,transformOrigin:"left center"},{scaleX:1,duration:.4,ease:"power3.out"},0);
tl.fromTo("#s3-k",{opacity:0},{opacity:1,duration:.3},.1);
tl.fromTo("#s3-h",{opacity:0,y:30},{opacity:1,y:0,duration:.5,ease:"power3.out"},.15);
tl.fromTo("#s3-p1",{opacity:0,y:20},{opacity:1,y:0,duration:.45,ease:"power3.out"},.9);
tl.fromTo("#s3-p2",{opacity:0,y:20},{opacity:1,y:0,duration:.45,ease:"power3.out"},1.5);
tl.fromTo(".s3-card",{opacity:0,y:18},{opacity:1,y:0,duration:.3,stagger:.05,ease:"power2.out"},2.1);
tl.fromTo("#s3-ret",{opacity:0,scale:1.8,x:-260,y:-60,transformOrigin:"0px 0px"},{opacity:1,scale:1,x:0,y:0,duration:1.1,ease:"power3.inOut"},3.0);
tl.fromTo(["#s3-hot","#s3-hotfill"],{opacity:0},{opacity:1,duration:.25},4.1);
""")

# ---------------------------------------------------------------- 4 шесть этапов
steps = ["План", "Наш бренд и аудитория", "Выбор конкурентов", "Реклама", "Инста и покупатели", "Итоговый отчёт"]
rows4 = []
y = TOP + 110
for i, name in enumerate(steps, 1):
    rows4.append(f'<div id="s4-st{i}" class="s4-st{" s4-fin" if i == 6 else ""}" style="top:{y}px"><span>0{i}</span><b>{name}</b></div>')
    y += 92
    if i < 6:
        rows4.append(f'<div id="s4-sp{i}" class="s4-stop" style="top:{y}px"><i class="oct"></i><em>моё «ок»</em></div>')
        y += 46
scene("s4", 8, """
.s4-st{position:absolute;left:72px;right:72px;height:92px;display:flex;align-items:center;gap:30px;padding:0 34px;
 background:#111111;border:1px solid #262626;border-radius:14px}
.s4-fin{border-color:#9E2E31}
.s4-st span{font:500 28px "Geist Mono",monospace;color:#C14649}
.s4-st b{font:600 38px/1 "Unbounded",sans-serif;letter-spacing:-.01em}
.s4-stop{position:absolute;left:133px;height:46px;display:flex;align-items:center;gap:20px}
.s4-stop em{font:400 28px "Geist Mono",monospace;font-style:normal;color:#A0A0A0}
#s4-foot{position:absolute;left:72px;right:72px;top:1150px;display:flex;align-items:center;gap:24px;font:600 40px/1.3 "SMR Inter",sans-serif}
""", f"""
{kicker("s4", TOP, "Шесть этапов")}
{"".join(rows4)}
<div id="s4-foot"><i class="oct"></i>После каждого этапа - отчёт и стоп, пока я не скажу «ок»</div>
""", """
tl.fromTo("#s4-bar",{scaleX:0,transformOrigin:"left center"},{scaleX:1,duration:.4,ease:"power3.out"},0);
tl.fromTo("#s4-k",{opacity:0},{opacity:1,duration:.3},.1);
for (let i = 1; i <= 6; i++) {
  const at = .3 + (i-1)*.62;
  tl.fromTo("#s4-st"+i,{opacity:0,x:-40},{opacity:1,x:0,duration:.35,ease:"power3.out"},at);
  if (i < 6) tl.fromTo("#s4-sp"+i,{opacity:0,scale:.6,transformOrigin:"0% 50%"},{opacity:1,scale:1,duration:.25,ease:"back.out(2)"},at+.36);
}
tl.fromTo("#s4-foot",{opacity:0,y:20},{opacity:1,y:0,duration:.4,ease:"power3.out"},4.1);
""")

# ---------------------------------------------------------------- 5 трек и шлагбаум
def track_svg():
    xs = [26 + i * 176.8 for i in range(6)]
    y = 196
    gx = xs[3] - 70
    p = [f'<line id="s5-done" x1="{xs[0]}" y1="{y}" x2="{gx}" y2="{y}" stroke="#DEDEDE" stroke-width="4" stroke-dasharray="{gx-xs[0]}" stroke-dashoffset="{gx-xs[0]}"/>',
         f'<line id="s5-rest" x1="{gx}" y1="{y}" x2="{xs[5]}" y2="{y}" stroke="#3A3A3A" stroke-width="4" stroke-dasharray="2 14" stroke-linecap="round"/>']
    for i, x in enumerate(xs):
        done = i < 3
        p.append(f'<circle id="s5-n{i}" cx="{x}" cy="{y}" r="19" fill="#0A0A0A" stroke="{"#DEDEDE" if done else "#3A3A3A"}" stroke-width="4"/>')
        p.append(f'<text x="{x}" y="{y+70}" text-anchor="middle" font-family="Geist Mono" font-size="28" fill="{"#A0A0A0" if done else "#7A7A7A"}">0{i+1}</text>')
    dx = xs[2] - 36
    p.append(f'<g id="s5-doc"><g transform="translate({dx},{y-150})"><rect width="72" height="92" rx="5" fill="#FAFAFA"/>'
             '<rect x="13" y="18" width="46" height="6" fill="#0A0A0A"/><rect x="13" y="34" width="36" height="6" fill="#0A0A0A"/>'
             '<rect x="13" y="50" width="42" height="6" fill="#0A0A0A"/><rect x="13" y="66" width="26" height="6" fill="#9E2E31"/></g>'
             f'<text x="{xs[2]}" y="{y-168}" text-anchor="middle" font-family="Geist Mono" font-size="28" fill="#A0A0A0">отчёт</text></g>')
    oct_ = "M-14,-34 L14,-34 L34,-14 L34,14 L14,34 L-14,34 L-34,14 L-34,-14 Z"
    p.append(f'<g id="s5-gate"><line x1="{gx}" y1="{y-120}" x2="{gx}" y2="{y+40}" stroke="#9E2E31" stroke-width="7"/>'
             f'<path d="{oct_}" transform="translate({gx},{y-128})" fill="#9E2E31"/></g>')
    p.append(f'<text id="s5-wait" x="{gx+52}" y="{y-118}" font-family="Geist Mono" font-size="28" fill="#C14649">ждёт моё «ок»</text>')
    return ('<svg width="936" height="290" viewBox="0 0 936 290" xmlns="http://www.w3.org/2000/svg"><defs>'
            + PRINT.format(id="s5-print") + '</defs><g filter="url(#s5-print)">' + "".join(p) + '</g></svg>')

scene("s5", 9.5, """
#s5-track{position:absolute;left:72px;top:480px}
""", f"""
{kicker("s5", TOP, "Главное в нём не объём")}
<div id="s5-h" class="h" style="top:{TOP+78}px">Он не делает ни шага без&nbsp;меня</div>
<div id="s5-track">{track_svg()}</div>
<div id="s5-p1" class="p" style="top:840px">После каждого этапа агент пишет отчёт и останавливается. Дальше не пойдёт, пока я не скажу «ок, принимаю».</div>
<div id="s5-p2" class="p" style="top:1060px">Перепрыгнуть этап тоже нельзя - это зашито в сам скилл, а не держится на честном слове модели.</div>
""", """
tl.fromTo("#s5-bar",{scaleX:0,transformOrigin:"left center"},{scaleX:1,duration:.4,ease:"power3.out"},0);
tl.fromTo("#s5-k",{opacity:0},{opacity:1,duration:.3},.1);
tl.fromTo("#s5-h",{opacity:0,y:30},{opacity:1,y:0,duration:.5,ease:"power3.out"},.15);
const len = parseFloat(document.querySelector("#s5-done").getAttribute("stroke-dasharray"));
tl.fromTo("#s5-done",{attr:{"stroke-dashoffset":len}},{attr:{"stroke-dashoffset":0},duration:1.4,ease:"none"},.8);
[0,1,2].forEach(i => tl.to("#s5-n"+i,{attr:{fill:"#DEDEDE"},duration:.15},.8 + i*.52));
tl.fromTo("#s5-doc",{opacity:0,y:-30},{opacity:1,y:0,duration:.4,ease:"power3.out"},2.0);
tl.fromTo("#s5-gate",{opacity:0,y:40},{opacity:1,y:0,duration:.35,ease:"back.out(2)"},2.3);
tl.fromTo("#s5-wait",{opacity:0},{opacity:1,duration:.3},2.6);
tl.fromTo("#s5-p1",{opacity:0,y:20},{opacity:1,y:0,duration:.45,ease:"power3.out"},2.8);
tl.fromTo("#s5-p2",{opacity:0,y:20},{opacity:1,y:0,duration:.45,ease:"power3.out"},3.6);
""")

# ---------------------------------------------------------------- 6 нет доказательства
chain = ["что увидел", "где именно", "как я это понимаю", "какое может быть другое объяснение",
         "что это значит для нашего бизнеса", "насколько уверен"]
rows6 = "".join(f'<div id="s6-r{i}" class="s6-r" style="top:{TOP+300+i*92}px"><span>0{i+1}</span>{c}</div>'
                for i, c in enumerate(chain))
scene("s6", 8, """
.s6-r{position:absolute;left:72px;right:72px;height:92px;display:flex;align-items:center;gap:30px;border-bottom:1px solid #262626;
 font:400 38px/1.25 "SMR Inter",sans-serif;color:#DEDEDE}
.s6-r span{font:500 28px "Geist Mono",monospace;color:#C14649}
#s6-note{position:absolute;left:72px;right:72px;top:1110px;font:400 36px/1.4 "SMR Inter",sans-serif;color:#A0A0A0}
#s6-note b{color:#FAFAFA;font-weight:600}
""", f"""
{kicker("s6", TOP, "Правило")}
<div id="s6-h" class="h" style="top:{TOP+78}px">Нет доказательства -<br>нет вывода</div>
{rows6}
<div id="s6-note">Нельзя написать <b>«конкурент снимает крутые видео»</b>, если ролики фактически не разобраны.</div>
""", """
tl.fromTo("#s6-bar",{scaleX:0,transformOrigin:"left center"},{scaleX:1,duration:.4,ease:"power3.out"},0);
tl.fromTo("#s6-k",{opacity:0},{opacity:1,duration:.3},.1);
tl.fromTo("#s6-h",{opacity:0,y:30},{opacity:1,y:0,duration:.5,ease:"power3.out"},.15);
for (let i = 0; i < 6; i++) tl.fromTo("#s6-r"+i,{opacity:0,x:-30},{opacity:1,x:0,duration:.3,ease:"power3.out"},.9 + i*.45);
tl.fromTo("#s6-note",{opacity:0,y:20},{opacity:1,y:0,duration:.45,ease:"power3.out"},4.0);
""")

# ---------------------------------------------------------------- 7 сайт + глаз
scene("s7", 5, """
#s7-eye{position:absolute;width:760px;height:760px;right:-230px;top:640px}
#s7-shell{position:absolute;inset:0;background:url('assets/eye-shell.png') center/contain no-repeat;opacity:.92}
#s7-iris{position:absolute;width:278px;height:278px;left:278px;top:248px;background:url('assets/eye-iris.png') center/contain no-repeat}
#s7-site{position:absolute;left:72px;top:1060px;font:800 96px/1 "Unbounded",sans-serif;letter-spacing:-.03em}
#s7-hint{position:absolute;left:72px;top:1190px;font:400 28px "Geist Mono",monospace;color:#A0A0A0;letter-spacing:.04em}
""", f"""
<div id="s7-eye" data-layout-ignore data-layout-allow-overflow><div id="s7-iris"></div><div id="s7-shell"></div></div>
{kicker("s7", TOP, "Полный разбор")}
<div id="s7-h" class="h" style="top:{TOP+78}px">Как агент «смотрит» ролики, что ему нельзя без меня и что дало реальное исследование</div>
<div id="s7-site">ai.bysmr.uz</div>
<div id="s7-hint">ссылка в шапке профиля</div>
""", """
tl.fromTo("#s7-bar",{scaleX:0,transformOrigin:"left center"},{scaleX:1,duration:.4,ease:"power3.out"},0);
tl.fromTo("#s7-k",{opacity:0},{opacity:1,duration:.3},.1);
tl.fromTo("#s7-h",{opacity:0,y:30},{opacity:1,y:0,duration:.5,ease:"power3.out"},.15);
tl.fromTo("#s7-shell",{opacity:0,scaleY:.15,transformOrigin:"50% 50%"},{opacity:.92,scaleY:1,duration:.7,ease:"power3.out"},1.0);
tl.fromTo("#s7-iris",{opacity:0,scale:.6,rotation:-30},{opacity:1,scale:1,rotation:0,duration:.9,ease:"power3.out"},1.2);
tl.fromTo("#s7-site",{opacity:0,y:30},{opacity:1,y:0,duration:.5,ease:"power3.out"},1.8);
tl.fromTo("#s7-hint",{opacity:0},{opacity:1,duration:.4},2.3);
tl.fromTo("#s7-iris",{x:0},{x:-18,duration:1.6,ease:"sine.inOut"},3.0);
""")


def write():
    comp = ROOT / "compositions"
    comp.mkdir(exist_ok=True)
    t = 0.0
    hosts = []
    for i, (sid, dur, css, body, js) in enumerate(SCENES):
        (comp / f"{sid}.html").write_text(f"""<template>
<style>{FONTS}{BASE.replace("#root", "#root")}{css}</style>
<div id="root" data-composition-id="{sid}" data-width="{W}" data-height="{H}"><div id="{sid}-cam" class="cam">{body}</div></div>
<script>
const tl = gsap.timeline({{ paused: true }});
{js}
tl.fromTo("#{sid}-cam",{{scale:1}},{{scale:1.035,duration:{dur},ease:"none"}},0);
window.__timelines["{sid}"] = tl;
</script>
</template>
""", encoding="utf-8")
        hosts.append(f'<div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" '
                     f'data-start="{t:.2f}" data-duration="{dur}" data-track-index="1" data-track-kind="graphics" '
                     f'data-width="{W}" data-height="{H}"></div>')
        t += dur
    total = round(t, 2)
    # прогресс серии — ниже полосы текста, только графика
    segs = "".join(f'<div class="seg"><i id="pg{i}" class="clip" data-start="{sum(s[1] for s in SCENES[:i]):.2f}" '
                   f'data-duration="{total - sum(s[1] for s in SCENES[:i]):.2f}" data-track-index="2"></i></div>'
                   for i in range(len(SCENES)))
    (ROOT / "index.html").write_text(f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={W}, height={H}" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:{W}px; height:{H}px; overflow:hidden; background:#0A0A0A; }}
#root {{ position:relative; width:100%; height:100%; background:#0A0A0A; }}
#decor {{ position:absolute; left:50%; top:1460px; width:1300px; height:1300px; margin-left:-650px; opacity:.22; }}
#decor-spin {{ position:absolute; inset:0; background:url('assets/eye-iris.png') center/contain no-repeat; }}
#decor-fade {{ position:absolute; left:0; right:0; top:1440px; height:200px; background:linear-gradient(#0A0A0A,rgba(10,10,10,0)); }}
#progress {{ position:absolute; left:72px; right:72px; top:1400px; display:flex; gap:10px; z-index:50; }}
#progress .seg {{ flex:1; height:4px; background:#262626; position:relative; overflow:hidden; }}
#progress .seg i {{ position:absolute; inset:0; background:#9E2E31; }}
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="{W}" data-height="{H}">
{chr(10).join(hosts)}
<div id="decor" class="clip" data-start="0" data-duration="{total}" data-track-index="3" data-layout-ignore data-layout-allow-overflow><div id="decor-spin"></div></div>
<div id="decor-fade"></div>
<div id="progress">{segs}</div>
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
tl.fromTo("#decor-spin",{{rotation:0}},{{rotation:24,duration:{total},ease:"none"}},0);
window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body>
</html>
""", encoding="utf-8")
    print("scenes", len(SCENES), "total", total)


if __name__ == "__main__":
    write()
