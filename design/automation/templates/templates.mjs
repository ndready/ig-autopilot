// onepage.habits creative templates. Each template returns a full HTML document
// sized for its format. render.mjs screenshots it to PNG.
import { C, sparklePath, ruled, sparkleField } from './shapes.mjs';

const esc = (s = '') => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Brand markup: ==hl==, [+$1] money in, [-$1] money out, **bold**, \n
export function md(s = '') {
  return esc(s)
    .replace(/==(.+?)==/g, '<mark>$1</mark>')
    .replace(/\[\+([^\]]+)\]/g, '<span class="in">+$1</span>')
    .replace(/\[-([^\]]+)\]/g, '<span class="out">−$1</span>')
    .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
    .replace(/\\n|\n/g, '<br>');
}

const VARIANTS = {
  cobalt: { bg: C.cobalt, fg: C.paper, acc: C.lime, soft: 'rgba(255,255,255,.72)', in: '#7CF2B8', out: '#FFB0A6', markBg: 'transparent', markFg: C.lime, panel: 'rgba(255,255,255,.1)', line: 'rgba(255,255,255,.28)' },
  lime:   { bg: C.lime, fg: C.ink, acc: C.cobalt, soft: 'rgba(14,14,20,.7)', in: '#0B7A47', out: '#C42A1C', markBg: C.cobalt, markFg: C.paper, panel: 'rgba(14,14,20,.07)', line: 'rgba(14,14,20,.25)' },
  paper:  { bg: C.paper, fg: C.ink, acc: C.cobalt, soft: 'rgba(14,14,20,.62)', in: '#0B7F4A', out: C.out, markBg: C.lime, markFg: C.ink, panel: C.mist, line: 'rgba(35,64,255,.25)', ruled: true },
  mist:   { bg: C.mist, fg: C.ink, acc: C.cobalt, soft: 'rgba(14,14,20,.62)', in: '#0B7F4A', out: C.out, markBg: C.lime, markFg: C.ink, panel: C.paper, line: 'rgba(35,64,255,.25)' },
  ink:    { bg: C.ink, fg: C.paper, acc: C.lime, soft: 'rgba(255,255,255,.66)', in: '#7CF2B8', out: '#FF8A7E', markBg: 'transparent', markFg: C.lime, panel: 'rgba(255,255,255,.08)', line: 'rgba(255,255,255,.22)' }
};

function shell({ w, h, variant, body, fontsHref, extraCss = '' }) {
  const v = VARIANTS[variant] || VARIANTS.cobalt;
  const bgImg = v.ruled ? `url("data:image/svg+xml;utf8,${encodeURIComponent(ruled(w, h))}")` : 'none';
  return `<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="${fontsHref}">
<style>
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:${w}px;height:${h}px;overflow:hidden}
body{background:${v.bg} ${bgImg} no-repeat;color:${v.fg};font:500 42px/1.32 Rubik,sans-serif;position:relative;-webkit-font-smoothing:antialiased}
.frame{position:absolute;inset:0;padding:96px 96px 84px ${v.ruled ? 168 : 96}px;display:flex;flex-direction:column}
.top{display:flex;justify-content:space-between;align-items:center;height:56px}
.pg{font:400 40px/1 "Patrick Hand",cursive;color:${v.acc}}
.foot{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;font-size:26px;font-weight:500;color:${v.soft};padding-top:28px}
.foot b{color:${v.fg};font-weight:700}
.disp{font-family:Rubik,sans-serif;font-style:italic;font-weight:900;letter-spacing:-.03em;line-height:1.04;padding:0 .12em .08em 0}
.hand{font-family:"Patrick Hand",cursive;font-weight:400}
mark{background:${v.markBg === 'transparent' ? 'none' : `linear-gradient(transparent 8%,${v.markBg} 8% 94%,transparent 94%)`};color:${v.markFg};padding:${v.markBg === 'transparent' ? '0' : '0 .08em'};-webkit-box-decoration-break:clone;box-decoration-break:clone}
.in{color:${v.in}}.out{color:${v.out}}
.fit{overflow:hidden}
.sp{position:absolute;pointer-events:none}
.acc{color:${v.acc}}.soft{color:${v.soft}}
.panel{background:${v.panel};border-radius:28px}
${extraCss}
</style></head><body>${body}
<script>
// shrink-to-fit: every .fit element gets its font reduced until it no longer overflows
document.fonts.ready.then(()=>{document.querySelectorAll('.fit').forEach(el=>{let f=parseFloat(getComputedStyle(el).fontSize);const min=+el.dataset.min||28;const over=()=>el.scrollHeight>el.clientHeight+6||el.scrollWidth>el.clientWidth+6;while(over()&&f>min){f-=2;el.style.fontSize=f+'px'}if(over())document.body.dataset.overflow=(document.body.dataset.overflow||'')+el.dataset.name+' '});document.body.dataset.ready='1'});
</script></body></html>`;
}

const spark = (x, y, r, color, op = 1) => `<svg class="sp" style="left:${x - r}px;top:${y - r}px" width="${r * 2}" height="${r * 2}" viewBox="${x - r} ${y - r} ${r * 2} ${r * 2}"><path d="${sparklePath(x, y, r)}" fill="${color}" fill-opacity="${op}"/></svg>`;
const sparkWord = (v) => `<svg width="30" height="30" viewBox="0 0 30 30" style="vertical-align:-3px;margin:0 2px"><path d="${sparklePath(15, 15, 13)}" fill="${VARIANTS[v].acc === C.cobalt ? C.cobalt : C.lime}"/></svg>`;
const handle = (v) => `<span>@onepage${sparkWord(v)}habits</span>`;
const top = (d, v) => `<div class="top"><span class="pg">${esc(d.page || '')}</span>${d.counter ? `<span class="pg" style="font-size:34px">${esc(d.counter)}</span>` : ''}</div>`;
const foot = (d, v, right) => `<div class="foot">${d.hide_handle ? '<span></span>' : handle(v)}<span>${right}</span></div>`;

const T = {};

T.cover = (d, v) => ({
  w: 1080, h: 1350,
  body: `${v === 'cobalt' || v === 'ink' ? spark(930, 210, 70, C.lime) + spark(860, 330, 26, C.lime, .8) : spark(930, 210, 70, C.cobalt) + spark(860, 330, 26, C.cobalt, .7)}
  <div class="frame">${top(d, v)}
   ${d.kicker ? `<div class="hand acc" style="font-size:48px;margin-top:120px">${md(d.kicker)}</div>` : '<div style="margin-top:150px"></div>'}
   <div class="disp fit" data-name="hook" data-min="72" style="font-size:132px;flex:1;margin-top:18px;max-height:760px">${md(d.hook)}</div>
   ${d.sub ? `<div class="fit" data-name="sub" style="font-size:44px;max-height:180px;margin-top:24px">${md(d.sub)}</div>` : ''}
   ${foot(d, v, `<b class="acc">${esc(d.swipe || 'swipe')} →</b>`)}
  </div>`
});

T.step = (d, v) => ({
  w: 1080, h: 1350,
  body: `<div class="frame">${top(d, v)}
   <div class="hand acc" style="font-size:52px;margin-top:70px">${md(d.label || '')}</div>
   <div class="disp fit" data-name="title" data-min="52" style="font-size:88px;max-height:380px;margin-top:10px">${md(d.title)}</div>
   ${d.body ? `<div class="fit" data-name="body" style="font-size:44px;max-height:260px;margin-top:34px">${md(d.body)}</div>` : ''}
   ${(d.math && d.math.length) ? `<div class="panel fit" data-name="math" style="margin-top:40px;padding:34px 40px;font:400 58px/1.3 'Patrick Hand',cursive;max-height:420px">${d.math.map((l) => l.startsWith('=') ? `<div style="border-top:6px double currentColor;margin-top:10px;padding-top:8px">${md(l)}</div>` : `<div>${md(l)}</div>`).join('')}</div>` : ''}
   <div style="flex:1"></div>
   ${foot(d, v, esc(d.right || 'swipe →'))}
  </div>`
});

T.table = (d, v) => ({
  w: 1080, h: 1350,
  extraCss: `table{width:100%;border-collapse:collapse;font-size:46px}td{padding:20px 0;border-bottom:3px solid ${VARIANTS[v].line}}td+td{text-align:right;font-variant-numeric:tabular-nums;font-weight:700}tr.total td{border-bottom:0;border-top:8px double currentColor;font-weight:900;font-style:italic;font-size:54px}`,
  body: `<div class="frame">${top(d, v)}
   <div class="hand acc" style="font-size:48px;margin-top:60px">${md(d.kicker || 'screenshot this')}</div>
   <div class="disp fit" data-name="title" data-min="52" style="font-size:84px;max-height:250px;margin-top:8px">${md(d.title)}</div>
   <div class="fit" data-name="table" style="margin-top:36px;max-height:620px"><table>${(d.rows || []).map(([a, b]) => `<tr><td>${md(a)}</td><td>${md(b)}</td></tr>`).join('')}${d.total ? `<tr class="total"><td>${md(d.total[0])}</td><td>${md(d.total[1])}</td></tr>` : ''}</table></div>
   <div style="flex:1"></div>
   ${foot(d, v, esc(d.right || 'examples, not advice'))}
  </div>`
});

T.cta = (d, v) => ({
  w: 1080, h: 1350,
  extraCss: `.chips{display:flex;gap:18px;flex-wrap:wrap;margin-top:44px}.chip{display:flex;align-items:center;gap:14px;border-radius:999px;padding:20px 34px;font-size:40px;font-weight:700;background:${VARIANTS[v].panel};border:3px solid ${VARIANTS[v].line}}`,
  body: `${spark(900, 1010, 120, VARIANTS[v].acc, .9)}${spark(760, 1150, 40, VARIANTS[v].acc, .7)}
  <div class="frame">${top(d, v)}
   <div class="disp fit" data-name="title" data-min="64" style="font-size:120px;margin-top:150px;max-height:520px">${md(d.title)}</div>
   ${d.body ? `<div class="fit" data-name="body" style="font-size:46px;margin-top:30px;max-height:200px">${md(d.body)}</div>` : ''}
   <div class="chips">${(d.chips || ['save', 'send', 'follow']).map((c) => `<span class="chip">${c === 'save' ? '⌑' : c === 'send' ? '➤' : '+'} ${esc(c)}</span>`).join('')}</div>
   <div style="flex:1"></div>
   ${foot(d, v, esc(d.right || 'examples, not advice'))}
  </div>`
});

T.stat = (d, v) => ({
  w: 1080, h: 1350,
  body: `${spark(910, 250, 56, VARIANTS[v].acc)}
  <div class="frame">${top({ page: d.page || 'reality check', ...d }, v)}
   <div class="disp acc fit" data-name="stat" data-min="140" style="font-size:300px;line-height:1;margin-top:110px;max-height:360px;white-space:nowrap">${md(d.stat)}</div>
   <div class="disp fit" data-name="statement" data-min="48" style="font-size:76px;margin-top:30px;max-height:380px">${md(d.statement)}</div>
   ${d.note ? `<div class="hand fit soft" data-name="note" style="font-size:50px;margin-top:30px;max-height:150px">${md(d.note)}</div>` : ''}
   <div style="flex:1"></div>
   ${foot(d, v, `source: ${esc(d.source || 'MISSING')}`)}
  </div>`
});

T.hottake = (d, v) => ({
  w: 1080, h: 1350,
  body: `${spark(900, 1040, 70, VARIANTS[v].acc)}${spark(790, 1140, 26, VARIANTS[v].acc, .7)}
  <div class="frame" style="justify-content:center">
   <div class="disp fit" data-name="text" data-min="56" style="font-size:112px;max-height:900px;margin-top:80px">${md(d.text)}</div>
   ${d.tag ? `<div style="margin-top:44px"><span style="display:inline-block;border-radius:999px;padding:14px 30px;font-size:34px;font-weight:700;background:${VARIANTS[v].panel};border:3px solid ${VARIANTS[v].line}">${esc(d.tag)}</span></div>` : ''}
   <div style="flex:1"></div>
   ${foot(d, v, esc(d.right || ''))}
  </div>`
});

T.reel_cover = (d, v) => ({
  w: 1080, h: 1920,
  body: `${spark(950, 190, 64, VARIANTS[v].acc)}${spark(150, 1590, 34, VARIANTS[v].acc, .8)}
  <div class="frame" style="padding-top:300px;padding-bottom:420px;justify-content:center">
   ${d.kicker ? `<div class="hand acc" style="font-size:64px;margin-bottom:24px">${md(d.kicker)}</div>` : ''}
   <div class="disp fit" data-name="hook" data-min="80" style="font-size:168px;flex:none;max-height:960px">${md(d.hook)}</div>
   ${d.sub ? `<div class="fit" data-name="sub" style="font-size:56px;margin-top:40px;max-height:200px">${md(d.sub)}</div>` : ''}
  </div>`
});

T.story_poll = (d, v) => ({
  w: 1080, h: 1920,
  extraCss: `.opt{background:#fff;color:${C.ink};border-radius:30px;padding:34px 40px;font-size:50px;font-weight:700;margin-top:20px;box-shadow:0 8px 0 rgba(0,0,0,.18)}`,
  body: `${spark(900, 360, 70, VARIANTS[v].acc)}
  <div class="frame" style="padding-top:290px;padding-bottom:300px">
   <div class="hand acc" style="font-size:56px">${md(d.kicker || 'quick poll')}</div>
   <div class="disp fit" data-name="question" data-min="64" style="font-size:112px;margin-top:20px;max-height:640px">${md(d.question)}</div>
   <div style="margin-top:40px">${(d.options || []).map((o) => `<div class="opt">${md(o)}</div>`).join('')}</div>
   <div style="flex:1"></div>
   ${d.link_label ? `<div style="text-align:center"><span style="display:inline-block;background:${VARIANTS[v].acc};color:${VARIANTS[v].acc === C.lime ? C.ink : C.paper};border-radius:999px;padding:24px 44px;font-size:42px;font-weight:800;font-style:italic">${esc(d.link_label)} ↓</span></div>` : ''}
  </div>`
});

// ---- visual slides (2026-12-04): show the idea instead of telling it
const num = (s = '') => { const m = String(s).replace(/,/g, '').match(/-?\d+(\.\d+)?/); return m ? parseFloat(m[0]) : 0; };
const plainTxt = (s = '') => String(s).replace(/==|\*\*/g, '').replace(/\[([+-])([^\]]+)\]/g, '$1$2');

T.bars = (d, v) => {
  const items = (d.items || []).slice(0, 4);
  const max = Math.max(...items.map((i) => num(i[1])), 1);
  const fills = [VARIANTS[v].acc, VARIANTS[v].fg, C.out, VARIANTS[v].soft];
  return {
    w: 1080, h: 1350,
    extraCss: `.bar{height:120px;border-radius:24px;display:flex;align-items:center;padding:0 28px;font:900 italic 60px/1 Rubik,sans-serif;white-space:nowrap}`,
    body: `<div class="frame">${top(d, v)}
     <div class="hand acc" style="font-size:52px;margin-top:60px">${md(d.label || 'the gap')}</div>
     <div class="disp fit" data-name="title" data-min="52" style="font-size:88px;max-height:300px;margin-top:10px">${md(d.title)}</div>
     <div style="margin-top:50px">${items.map(([a, b], k) => {
       const w = Math.max(16, Math.round(100 * num(b) / max));
       const bg = fills[k % fills.length];
       const dark = [C.lime, C.paper, C.mist].includes(bg) || bg === VARIANTS.paper.fg && false;
       const inside = w > 45;
       const col = inside ? ([C.lime, C.paper, C.mist].includes(bg) ? C.ink : C.paper) : VARIANTS[v].fg;
       return `<div style="font-size:44px;margin:26px 0 12px">${md(a)}</div>
        <div style="display:flex;align-items:center;gap:22px"><div class="bar" style="width:${w}%;background:${bg};color:${col}">${inside ? esc(plainTxt(b)) : ''}</div>${inside ? '' : `<span class="disp" style="font-size:60px">${esc(plainTxt(b))}</span>`}</div>`;
     }).join('')}</div>
     ${d.body ? `<div class="fit" data-name="body" style="font-size:42px;max-height:160px;margin-top:40px">${md(d.body)}</div>` : ''}
     <div style="flex:1"></div>
     ${foot(d, v, esc(d.right || 'swipe →'))}
    </div>`
  };
};

T.big = (d, v) => ({
  w: 1080, h: 1350,
  body: `${spark(920, 250, 60, VARIANTS[v].acc)}
  <div class="frame">${top(d, v)}
   <div class="hand acc" style="font-size:52px;margin-top:110px">${md(d.label || 'the real number')}</div>
   <div class="disp acc fit" data-name="number" data-min="120" style="font-size:280px;line-height:1;margin-top:10px;max-height:330px;white-space:nowrap">${md(d.number)}</div>
   <div class="disp fit" data-name="title" data-min="48" style="font-size:80px;margin-top:30px;max-height:360px">${md(d.title)}</div>
   ${d.body ? `<div class="fit" data-name="body" style="font-size:42px;max-height:180px;margin-top:30px">${md(d.body)}</div>` : ''}
   <div style="flex:1"></div>
   ${foot(d, v, esc(d.right || 'swipe →'))}
  </div>`
});

T.checklist = (d, v) => ({
  w: 1080, h: 1350,
  extraCss: `.ck{display:flex;gap:28px;align-items:flex-start;font-size:50px;font-weight:600;margin-top:34px}.box{flex:none;width:64px;height:64px;border-radius:16px;background:${VARIANTS[v].acc};color:${VARIANTS[v].acc === C.lime ? C.ink : C.paper};font:900 46px/64px Rubik,sans-serif;text-align:center;margin-top:2px}`,
  body: `<div class="frame">${top(d, v)}
   <div class="hand acc" style="font-size:52px;margin-top:60px">${md(d.label || 'do this tonight')}</div>
   <div class="disp fit" data-name="title" data-min="52" style="font-size:88px;max-height:280px;margin-top:10px">${md(d.title)}</div>
   <div class="fit" data-name="items" style="margin-top:30px;max-height:640px">${(d.items || []).slice(0, 5).map((it) => `<div class="ck"><span class="box">✓</span><span>${md(it)}</span></div>`).join('')}</div>
   <div style="flex:1"></div>
   ${foot(d, v, esc(d.right || 'save this →'))}
  </div>`
});

T.versus = (d, v) => {
  const L = d.left || {}, R = (typeof d.right === 'object' && d.right) || d.right_side || {};
  const card = (s, bg, fg, acc) => `<div style="flex:1 1 0;min-width:0;overflow:hidden;background:${bg};color:${fg};border-radius:32px;padding:40px 34px;display:flex;flex-direction:column">
     <div class="hand" style="font-size:50px;color:${acc}">${md(s.label || '')}</div>
     <div class="disp fit" data-name="value" data-min="48" style="font-size:104px;margin-top:20px;max-height:240px;white-space:nowrap">${md(s.value || '')}</div>
     <div class="fit" data-name="note" style="font-size:40px;margin-top:20px;max-height:300px">${md(s.note || '')}</div></div>`;
  const lbg = v === 'cobalt' ? C.ink : C.cobalt, rbg = v === 'lime' ? C.paper : C.lime;
  return {
    w: 1080, h: 1350,
    body: `<div class="frame">${top(d, v)}
     <div class="hand acc" style="font-size:52px;margin-top:60px">${md(d.label || 'this or that')}</div>
     <div class="disp fit" data-name="title" data-min="52" style="font-size:84px;max-height:260px;margin-top:10px">${md(d.title)}</div>
     <div style="display:flex;gap:26px;margin-top:44px;height:560px">${card(L, lbg, C.paper, C.lime)}${card(R, rbg, C.ink, C.cobalt)}</div>
     ${d.body ? `<div class="fit" data-name="body" style="font-size:42px;max-height:140px;margin-top:30px">${md(d.body)}</div>` : ''}
     <div style="flex:1"></div>
     ${foot(d, v, esc(d.footnote || 'swipe →'))}
    </div>`
  };
};

T.split = (d, v) => {
  const items = (d.items || []).slice(0, 5);
  const tot = items.reduce((a, i) => a + num(i[1]), 0) || 1;
  const cols = { cobalt: [C.lime, C.paper, '#FF8A7E', C.ink], paper: [C.cobalt, C.lime, C.out, C.ink], lime: [C.cobalt, C.ink, C.out, C.paper], ink: [C.lime, C.cobalt, '#FF8A7E', C.paper], mist: [C.cobalt, C.lime, C.out, C.ink] }[v] || [C.cobalt, C.lime, C.out, C.ink];
  return {
    w: 1080, h: 1350,
    body: `<div class="frame">${top(d, v)}
     <div class="hand acc" style="font-size:52px;margin-top:60px">${md(d.label || 'where it goes')}</div>
     <div class="disp fit" data-name="title" data-min="52" style="font-size:88px;max-height:280px;margin-top:10px">${md(d.title)}</div>
     <div style="display:flex;height:150px;border-radius:26px;overflow:hidden;margin-top:50px">${items.map((i, k) => `<div style="width:${100 * num(i[1]) / tot}%;background:${cols[k % cols.length]}"></div>`).join('')}</div>
     <div style="margin-top:40px">${items.map(([a, b], k) => `<div style="display:flex;align-items:center;gap:22px;font-size:48px;margin-top:22px"><span style="width:44px;height:44px;border-radius:10px;background:${cols[k % cols.length]};flex:none"></span><span style="flex:1">${md(a)}</span><b class="disp" style="font-size:56px">${esc(plainTxt(b))}</b></div>`).join('')}</div>
     <div style="flex:1"></div>
     ${foot(d, v, esc(d.right || 'swipe →'))}
    </div>`
  };
};

export const TEMPLATE_NAMES = Object.keys(T);

export function renderHTML(template, data, variant, fontsHref) {
  const fn = T[template];
  if (!fn) throw new Error(`unknown template "${template}". Use one of: ${TEMPLATE_NAMES.join(', ')}`);
  const v = VARIANTS[variant] ? variant : 'cobalt';
  const out = fn(data, v);
  return { w: out.w, h: out.h, html: shell({ w: out.w, h: out.h, variant: v, body: out.body, fontsHref, extraCss: out.extraCss || '' }) };
}
