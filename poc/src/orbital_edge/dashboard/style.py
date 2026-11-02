"""Design tokens and CSS of the TAS-facing dashboard (presentation only).

Direction: dark navy always (the owner's product-demo direction); a light variant is used only for printing (``@media print``); one cyan accent,
restrained semantic colours (green / amber / red) that never carry meaning alone (every status also has a
symbol and a word); system fonts only; 4 px spacing scale. No external resource of any kind: no font,
image, ``url(...)`` or ``@import``.

Contrast (WCAG 2.1 AA, 4.5:1 for text) of the token pairs below is checked by ``tests/test_dashboard_story.py``.
"""

from __future__ import annotations

DARK = {
    "bg": "#0b1220", "bg-nav": "#0b1220", "surface": "#131c2e", "surface-2": "#1b2742", "line": "#2a3a5c",
    "text": "#e8edf5", "muted": "#a3b3cc", "accent": "#38bdf8", "accent-bg": "#0f2d44",
    "good": "#4ade80", "good-bg": "#10301f", "warn": "#fbbf24", "warn-bg": "#33290d",
    "bad": "#f87171", "bad-bg": "#3a171b",
    "p-fifo": "#8497b5", "p-priority_only": "#c3cfe3", "p-orbital_edge": "#38bdf8", "p-edf": "#7385a6",
}
LIGHT = {
    "bg": "#f3f6fb", "bg-nav": "#f3f6fb", "surface": "#ffffff", "surface-2": "#e8eef7", "line": "#c9d4e5",
    "text": "#0f1a2e", "muted": "#42526b", "accent": "#0b6fa8", "accent-bg": "#dff1fb",
    "good": "#166534", "good-bg": "#dcf5e5", "warn": "#8a4b04", "warn-bg": "#fdf0d2",
    "bad": "#b42318", "bad-bg": "#fde4e1",
    "p-fifo": "#5b6e8c", "p-priority_only": "#2f4468", "p-orbital_edge": "#0b6fa8", "p-edf": "#8da0bd",
}

# (foreground token, background token) pairs that carry text; each must reach 4.5:1 in both themes.
TEXT_PAIRS = [("text", "bg"), ("text", "surface"), ("text", "surface-2"), ("muted", "bg"), ("muted", "surface"),
              ("muted", "surface-2"), ("accent", "bg"), ("accent", "surface"), ("accent", "accent-bg"),
              ("good", "surface"), ("good", "good-bg"), ("warn", "surface"), ("warn", "warn-bg"),
              ("bad", "surface"), ("bad", "bad-bg")]


def _tokens(t: dict) -> str:
    return "".join(f"--{k}:{v};" for k, v in t.items())


CSS = ":root{color-scheme:dark;" + _tokens(DARK) + "}" \
    "@media print{:root{color-scheme:light;" + _tokens(LIGHT) + "}}" + """
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:64px}@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;-webkit-text-size-adjust:100%}
a{color:var(--accent)}a:hover{text-decoration:none}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px;border-radius:4px}
code,.mono{font-family:ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace;font-size:12.5px}
.skip{position:absolute;left:-999px;top:8px;background:var(--surface);color:var(--text);padding:8px 12px;
border-radius:8px;z-index:20}.skip:focus{left:8px}
.wrap{max-width:1180px;margin:0 auto;padding:0 20px}
.topnav{position:sticky;top:0;z-index:10;background:var(--bg-nav);border-bottom:1px solid var(--line)}
.topnav .wrap{display:flex;gap:4px;align-items:center;overflow-x:auto;padding-top:8px;padding-bottom:8px}
.brand{font-weight:700;white-space:nowrap;margin-right:12px}
.topnav a{color:var(--muted);text-decoration:none;padding:6px 10px;border-radius:8px;white-space:nowrap;font-size:14px}
.topnav a:hover{color:var(--text);background:var(--surface)}
.hero{padding:44px 0 8px}
.eyebrow{color:var(--accent);font-weight:600;font-size:13px;letter-spacing:.08em;text-transform:uppercase}
h1{font-size:clamp(28px,4.2vw,42px);line-height:1.15;margin:8px 0 12px;letter-spacing:-.01em}
.lede{font-size:clamp(16px,2vw,19px);color:var(--muted);max-width:64ch;margin:0 0 20px}
section.block{padding:44px 0 4px}
h2{font-size:26px;line-height:1.25;margin:0 0 8px;letter-spacing:-.005em}
h3{font-size:17px;line-height:1.3;margin:0 0 8px}
h4{font-size:14px;margin:12px 0 6px}
.sub{color:var(--muted);max-width:74ch;margin:0 0 20px}
.muted{color:var(--muted)}.small{font-size:13px}
.grid{display:grid;gap:16px}
.g-kpi{grid-template-columns:repeat(auto-fit,minmax(168px,1fr))}
.g-two{grid-template-columns:repeat(auto-fit,minmax(min(100%,430px),1fr))}
.g-cards{grid-template-columns:repeat(auto-fill,minmax(min(100%,370px),1fr))}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:16px 18px;min-width:0}
.card.flat{background:transparent}#evidence .tablewrap+.card{margin-top:16px}
.kpi .num{font-size:34px;font-weight:700;line-height:1.1}.kpi .of{font-size:15px;color:var(--muted);font-weight:400}
.kpi .lbl{font-weight:600;margin-top:2px}.kpi .src{margin-top:8px}
.chip{display:inline-block;border:1px solid var(--line);background:var(--surface-2);color:var(--text);
border-radius:999px;padding:1px 9px;font-size:12px;line-height:1.6;margin:0 6px 4px 0;white-space:nowrap}
.chip-accent{background:var(--accent-bg);color:var(--accent);border-color:var(--accent)}
.chip-good{background:var(--good-bg);color:var(--good);border-color:var(--good)}
.chip-warn{background:var(--warn-bg);color:var(--warn);border-color:var(--warn)}
.chip-bad{background:var(--bad-bg);color:var(--bad);border-color:var(--bad)}
.chip-class{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:11px}
.strip{display:flex;flex-wrap:wrap;gap:6px 0;list-style:none;margin:0 0 24px;padding:0}
.strip li{display:flex;align-items:center;font-weight:600}
.strip li span.s{background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:6px 14px}
.strip li+li::before{content:"\\2192";color:var(--accent);margin:0 8px;font-weight:700}
.scope{border:1px solid var(--line);background:var(--surface);border-radius:12px;padding:16px 18px}
.scope dl{display:grid;grid-template-columns:minmax(150px,max-content) 1fr;gap:10px 18px;margin:12px 0 4px}
.scope dt{font-weight:600}.scope dd{margin:0}.scope .chips{margin-top:4px}
@media (max-width:640px){.scope dl{grid-template-columns:1fr}}
.lanes{display:grid;grid-template-columns:1fr 64px 1fr;gap:0;align-items:stretch}
.lane{border:1px solid var(--line);border-radius:12px;padding:16px 18px;background:var(--surface)}
.lane.sim{border-top:4px solid var(--accent)}.lane.local{border-top:4px solid var(--warn)}
.lane h3{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.lane ol{list-style:none;margin:8px 0 0;padding:0;counter-reset:st}.lane.local ol{counter-reset:st 4}
.lane li{counter-increment:st;position:relative;padding:8px 0 8px 40px;border-top:1px solid var(--line)}
.lane li:first-child{border-top:0}
.lane li::before{content:counter(st);position:absolute;left:0;top:8px;width:28px;height:28px;border-radius:50%;
background:var(--surface-2);border:1px solid var(--line);display:flex;align-items:center;justify-content:center;font-weight:700}
.lane li b{display:block}
.bridge{display:flex;align-items:center;justify-content:center;color:var(--accent);font-size:26px;font-weight:700}
@media (max-width:900px){.lanes{grid-template-columns:1fr}.bridge{transform:rotate(90deg);padding:8px 0}}
.note{border-left:4px solid var(--accent);background:var(--accent-bg);border-radius:0 8px 8px 0;padding:10px 14px;
margin:14px 0}
.group{margin:28px 0 10px}.group h3{font-size:19px;margin:0}.group p{margin:2px 0 12px;color:var(--muted)}
.scn h3{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.scn .id{font-family:ui-monospace,Consolas,monospace;font-size:13px;color:var(--accent)}
.test{margin:0 0 10px;font-style:normal}
table{border-collapse:collapse;width:100%}caption{text-align:left;padding:8px 10px}
th,td{padding:6px 10px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top}
th:first-child,td:first-child{text-align:left}
th{font-weight:600;color:var(--muted);font-size:13px;white-space:nowrap}
.tl th,.tl td{text-align:left}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px;background:var(--surface)}
.tablewrap th{white-space:normal}.tablewrap.tall table{min-width:520px}.tablewrap.tall{max-height:560px;overflow:auto}
.tablewrap.tall thead th{position:sticky;top:0;background:var(--surface-2);z-index:1}
.best{font-weight:700;color:var(--accent);font-size:11px;white-space:nowrap}dl.keyres{margin:0 0 8px}.kr{margin:0 0 10px}.kr dt{color:var(--muted);font-size:13px}.kr dd{margin:2px 0 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(86px,1fr));gap:4px 10px}.pv{display:flex;flex-direction:column;min-width:0}.pv-name{font-size:12px;color:var(--muted)}.pv-val{font-weight:700;font-size:18px;font-variant-numeric:tabular-nums}.pv.is-oe .pv-val{color:var(--accent)}
.legend{display:flex;flex-wrap:wrap;gap:8px 18px;margin:0 0 16px;padding:0;list-style:none}
.legend li{display:flex;gap:8px;align-items:baseline}
.sw{display:inline-block;width:14px;height:14px;border-radius:4px;flex:none;position:relative;top:2px}
.sw.p-fifo{background:var(--p-fifo)}.sw.p-priority_only{background:var(--p-priority_only)}
.sw.p-orbital_edge{background:var(--p-orbital_edge)}
.sw.p-edf{background:transparent;border:2px dashed var(--p-edf)}
figure.chart{margin:0}.chart figcaption{font-weight:600;margin-bottom:2px}
.chart .q{color:var(--muted);font-size:13px;margin:0 0 10px}
.bars{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.bar-row{display:grid;grid-template-columns:minmax(118px,150px) 1fr 76px;gap:10px;align-items:center}
.bar-label{font-size:13px}.bar-value{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.bar-track{height:14px;background:var(--surface-2);border-radius:7px;overflow:hidden;position:relative}
.bar-fill{display:block;height:100%;border-radius:7px;min-width:2px}
.bar-fill.p-fifo{background:var(--p-fifo)}.bar-fill.p-priority_only{background:var(--p-priority_only)}
.bar-fill.p-orbital_edge{background:var(--p-orbital_edge)}
.bar-fill.p-edf{background:transparent;border:2px dashed var(--p-edf)}
.bar-row.is-oe .bar-label{font-weight:700;color:var(--accent)}
.scale{color:var(--muted);font-size:12px;margin-top:8px}
.tradeoff h3{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.tradeoff ul{list-style:none;margin:6px 0 0;padding:0;display:grid;gap:6px}
.tradeoff li{display:grid;grid-template-columns:26px 1fr;gap:6px}
.mk{font-weight:800;text-align:center;border-radius:6px;height:22px;line-height:22px}
.mk.plus{background:var(--good-bg);color:var(--good)}.mk.minus{background:var(--bad-bg);color:var(--bad)}
.mk.mixed{background:var(--warn-bg);color:var(--warn)}.mk.eq{background:var(--surface-2);color:var(--muted)}
.vals{color:var(--muted);font-size:13px}
details{margin:10px 0}summary{cursor:pointer;font-weight:600;padding:4px 0}
details>summary::marker{color:var(--accent)}
details.tech{border-top:1px solid var(--line);margin-top:14px;padding-top:6px}
.st{display:inline-flex;gap:6px;align-items:center;white-space:nowrap}
.st i{font-style:normal;font-weight:800;width:18px;height:18px;border-radius:50%;display:inline-flex;align-items:center;
justify-content:center;font-size:11px}
.st.ok i{background:var(--good-bg);color:var(--good);border:1px solid var(--good)}
.st.bad i{background:var(--bad-bg);color:var(--bad);border:1px solid var(--bad)}
.st.open i{background:var(--surface-2);color:var(--muted);border:1px solid var(--line)}
.st.warn i{background:var(--warn-bg);color:var(--warn);border:1px solid var(--warn)}
.qhead{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin:0 0 12px}
.hint{color:var(--muted)}
.detail-list .ev{display:none}.detail-list .ev:target{display:block}
.detail-list:not(:has(:target)) .ev:first-child{display:block}
.ev h3{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.lifewrap{display:grid;grid-template-columns:4fr 3fr;gap:12px;margin:12px 0}
@media (max-width:900px){.lifewrap{grid-template-columns:1fr}}
.laneblock{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--surface-2)}
.laneblock.sim{border-top:3px solid var(--accent)}.laneblock.local{border-top:3px solid var(--warn)}
.lane-tag{font-size:12px;font-weight:600;color:var(--muted);letter-spacing:.04em;text-transform:uppercase}
ol.lifecycle{list-style:none;margin:8px 0 0;padding:0;display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:6px}
@media (max-width:640px){ol.lifecycle{grid-auto-flow:row}}
.step{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:8px;min-width:0}
.step .nm{font-weight:600;font-size:13px}.ts{display:block;overflow-wrap:anywhere;font-size:11px}.step .nt{font-size:12px;color:var(--muted);overflow-wrap:anywhere;margin-top:2px}
.step.ok{border-color:var(--good)}.step.bad{border-color:var(--bad)}.step.warn{border-color:var(--warn)}
.order{border:1px dashed var(--line);border-radius:8px;padding:8px 12px;margin:8px 0}
.panel{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:8px 0;overflow-x:auto}
.panel.sim{border-left:4px solid var(--accent)}.panel.wall{border-left:4px solid var(--warn)}
.panel h4{margin:0 0 6px}.basis{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:var(--muted)}
.basis-row{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media (max-width:900px){.basis-row{grid-template-columns:1fr}}
.ni{color:var(--muted);font-style:italic}
dl.kv{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:2px 14px;margin:0}
dl.kv dt{color:var(--muted)}dl.kv dd{margin:0;overflow-wrap:anywhere}
.hash{overflow-wrap:anywhere}
footer{margin:56px 0 40px;color:var(--muted);font-size:13px}
@media print{.topnav{display:none}.detail-list .ev{display:block}}
"""
