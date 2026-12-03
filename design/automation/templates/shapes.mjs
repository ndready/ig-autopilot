// Shared vector shapes for onepage.habits. Pure functions returning SVG markup.
export const C = {
  cobalt: '#2340FF', lime: '#E4FF4F', ink: '#0E0E14', paper: '#FFFFFF', mist: '#EEF0FF',
  in: '#12B76A', out: '#FF4D3D', pink: '#FF7AC6'
};

// Four-point sparkle centred on (cx, cy) with radius r.
export function sparklePath(cx, cy, r) {
  const a = 0.07 * r, b = 0.29 * r;
  return `M${cx} ${cy - r}C${cx + a} ${cy - b} ${cx + b} ${cy - a} ${cx + r} ${cy}` +
    `C${cx + b} ${cy + a} ${cx + a} ${cy + b} ${cx} ${cy + r}` +
    `C${cx - a} ${cy + b} ${cx - b} ${cy + a} ${cx - r} ${cy}` +
    `C${cx - b} ${cy - a} ${cx - a} ${cy - b} ${cx} ${cy - r}Z`;
}

// Heavy italic "1" drawn as a path (no font dependency), 100x100 space.
export const ONE = 'M31 47L33.5 33.5L54 20H69L58.5 80H41L48 40.5Z';

export function mark({ bg = C.cobalt, one = C.paper, spark = C.lime, small = true, rounded = 0, animated = false } = {}) {
  const anim = animated ? `<style>.t{transform-box:fill-box;transform-origin:center;animation:t 1.2s ease-in-out infinite}.t2{animation-delay:-.6s}@keyframes t{0%,100%{transform:scale(1) rotate(0)}50%{transform:scale(.6) rotate(45deg)}}@media(prefers-reduced-motion:reduce){.t{animation:none}}</style>` : '';
  const bgRect = bg ? `<rect width="100" height="100" rx="${rounded}" fill="${bg}"/>` : '';
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="1080" height="1080">${anim}${bgRect}` +
    `<path d="${ONE}" fill="${one}"/>` +
    `<path class="t" d="${sparklePath(76, 30, 13)}" fill="${spark}"/>` +
    (small ? `<path class="t t2" d="${sparklePath(71, 72, 6)}" fill="${spark}"/>` : '') +
    `</svg>`;
}

// Stroke icons on a 48 grid. Use currentColor so templates can tint them.
const I = (d) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="96" height="96" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
export const ICONS = {
  check: I('<path d="M10 25l9 9 19-20"/>'),
  cross: I('<path d="M13 13l22 22M35 13L13 35"/>'),
  arrow_right: I('<path d="M8 24h30M28 14l10 10-10 10"/>'),
  arrow_up: I('<path d="M24 40V10M14 20l10-10 10 10"/>'),
  arrow_down: I('<path d="M24 8v30M14 28l10 10 10-10"/>'),
  calendar: I('<rect x="7" y="10" width="34" height="31" rx="5"/><path d="M7 19h34M16 6v8M32 6v8"/>'),
  card: I('<rect x="5" y="11" width="38" height="27" rx="5"/><path d="M5 19h38M12 30h8"/>'),
  coin: I('<circle cx="24" cy="24" r="17"/><path d="M29 18c-1-2-3-3-5-3-3 0-5 2-5 4 0 5 10 3 10 9 0 2-2 4-5 4-3 0-5-1-6-3M24 12v3M24 33v3"/>'),
  piggy: I('<path d="M9 24c0-8 7-13 16-13 6 0 10 2 13 5l5-1-2 6c1 1 1 3 1 4h3v6h-4c-1 2-3 4-5 5v5h-6v-3h-8v3h-6v-6c-4-3-7-6-7-11z"/><circle cx="33" cy="22" r="1.5" fill="currentColor"/>'),
  cart: I('<path d="M5 8h6l5 22h22l4-15H14"/><circle cx="19" cy="38" r="3"/><circle cx="35" cy="38" r="3"/>'),
  home: I('<path d="M6 22L24 8l18 14M11 18v22h26V18"/><path d="M20 40V29h8v11"/>'),
  phone: I('<rect x="13" y="5" width="22" height="38" rx="5"/><path d="M21 37h6"/>'),
  repeat: I('<path d="M38 16H14a7 7 0 0 0-7 7v2M10 32h24a7 7 0 0 0 7-7v-2"/><path d="M32 10l6 6-6 6M16 38l-6-6 6-6"/>'),
  clock: I('<circle cx="24" cy="24" r="17"/><path d="M24 14v10l7 5"/>'),
  receipt: I('<path d="M11 5h26v38l-4.3-3-4.4 3-4.3-3-4.3 3-4.4-3-4.3 3z"/><path d="M17 15h14M17 23h14M17 31h8"/>'),
  alert: I('<path d="M24 6L4 41h40z"/><path d="M24 19v10M24 35v.5"/>'),
  bank: I('<path d="M6 18L24 7l18 11M9 18v19M19 18v19M29 18v19M39 18v19M5 41h38"/>'),
  sparkle: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="96" height="96"><path d="${sparklePath(24, 24, 20)}" fill="currentColor"/></svg>`
};

// Background patterns at canvas size.
export function ruled(w, h, color = C.cobalt, op = 0.14, step = 54, margin = true) {
  let lines = '';
  for (let y = step * 3; y < h; y += step) lines += `<line x1="0" y1="${y}" x2="${w}" y2="${y}"/>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}"><rect width="${w}" height="${h}" fill="#fff"/><g stroke="${color}" stroke-opacity="${op}" stroke-width="2">${lines}</g>` +
    (margin ? `<line x1="120" y1="0" x2="120" y2="${h}" stroke="${C.out}" stroke-opacity=".5" stroke-width="2.5"/>` : '') + `</svg>`;
}
export function dots(w, h, color, op = 0.18, step = 36) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}"><defs><pattern id="d" width="${step}" height="${step}" patternUnits="userSpaceOnUse"><circle cx="${step / 2}" cy="${step / 2}" r="2.4" fill="${color}" fill-opacity="${op}"/></pattern></defs><rect width="${w}" height="${h}" fill="url(#d)"/></svg>`;
}
export function sparkleField(w, h, color = C.lime, n = 7, seed = 7) {
  let s = seed, out = '';
  const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < n; i++) {
    const x = 80 + rnd() * (w - 160), y = 80 + rnd() * (h - 160), r = 10 + rnd() * 26;
    out += `<path d="${sparklePath(+x.toFixed(1), +y.toFixed(1), +r.toFixed(1))}" fill="${color}" fill-opacity="${(0.5 + rnd() * 0.5).toFixed(2)}"/>`;
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${out}</svg>`;
}

// Stickers: rounded pill with hard offset shadow, slight tilt.
export function sticker(text, { bg = C.lime, fg = C.ink, tilt = -4, w = 420, h = 130 } = {}) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w + 20} ${h + 20}" width="${w + 20}" height="${h + 20}"><g transform="rotate(${tilt} ${w / 2} ${h / 2})">` +
    `<rect x="14" y="14" width="${w - 10}" height="${h - 10}" rx="${(h - 10) / 2}" fill="${C.ink}"/>` +
    `<rect x="4" y="4" width="${w - 10}" height="${h - 10}" rx="${(h - 10) / 2}" fill="${bg}" stroke="#fff" stroke-width="6"/>` +
    `<text x="${(w - 2) / 2}" y="${h / 2 + 14}" text-anchor="middle" font-family="Rubik, sans-serif" font-style="italic" font-weight="900" font-size="46" fill="${fg}">${text}</text></g></svg>`;
}
