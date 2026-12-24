// Рисует кадр ролика по plan.json. Все времена — секунды от начала ролика.
const $ = (cls, parent, html = '') => { const e = document.createElement('div'); e.className = cls; e.innerHTML = html; parent.append(e); return e; };
const esc = s => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const out3 = x => 1 - (1 - cl(x)) ** 3;
const pop = x => { x = cl(x); return x === 1 ? 1 : 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2; };
const OUT = .2, IN = .2;             // размытие в конце и в начале кадра
let P, upd = [];
// появление из размытия: проявляется, чуть подъезжает снизу
const blurIn = (e, t0, { y = 26, base = '', dur = .3, sc = 0 } = {}) => upd.push(t => {
  const k = out3((t - t0) / dur);
  e.style.opacity = t < t0 ? 0 : k;
  e.style.filter = k < 1 ? `blur(${(1 - k) * 16}px)` : '';
  e.style.transform = `${base} translateY(${(1 - k) * y}px) scale(${1 + sc * (1 - k)})`;
});
const popIn = (e, t0, base = '') => upd.push(t => {
  const x = (t - t0) / .28; e.style.opacity = t < t0 ? 0 : cl(x * 3); e.style.transform = `${base} scale(${t < t0 ? 0 : pop(x)})`;
});
// "*слово* обычные." -> слово лаймовое, последний знак препинания тоже
const rich = s => {
  const m = s.match(/^(.*?)([.?!…]*)$/s);
  return m[1].split('*').map((p, i) => p && `<i class="${i % 2 ? 'a' : ''}">${esc(p)}</i>`).join('') + (m[2] ? `<i class="a">${m[2]}</i>` : '');
};
const fit = (e, inner, size, max = 960) => { e.style.fontSize = size + 'px'; const w = inner.offsetWidth; if (w > max) e.style.fontSize = Math.floor(size * max / w) + 'px'; };

// крупная строка: растянута вширь и сплюснута -> встаёт на место
function big(parent, b, top, size) {
  const e = $('big', parent, `<b>${rich(b.text)}</b>`), k = e.firstChild;
  e.style.top = top + 'px'; fit(e, k, b.size || size);
  upd.push(t => {
    const x = out3((t - b.t) / .3), o = b.out ? cl((t - b.out + .15) / .15) : 0;
    e.style.opacity = t < b.t ? 0 : x * (1 - o);
    k.style.transform = `scale(${1 + .16 * (1 - x) + .06 * o},${1 - .45 * (1 - x)})`;
    k.style.filter = x < 1 || o ? `blur(${(1 - x) * 13 + o * 13}px)` : '';
  });
}
function caption(parent, c) {
  const y = c.y ?? 1235;
  if (c.small) {
    const e = $('small', parent); e.style.top = y + 'px';
    e.innerHTML = c.small.map(([w]) => `<span>${esc(w)}</span>`).join(' ');
    if (e.scrollWidth > 1000) e.style.fontSize = 50 * 1000 / e.scrollWidth + 'px';
    [...e.children].forEach((s, i) => blurIn(s, c.small[i][1], { y: 10, dur: .22 }));
  }
  (c.big ? [c.big].flat() : []).forEach(b => big(parent, b, y + 55, 122));
}
const check = `<svg viewBox="0 0 70 70"><rect width="70" height="70" rx="18" fill="var(--acc)"/><path d="M22 36l9 9 18-19" fill="none" stroke="#111" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

function build(plan) {
  P = plan;
  if (P.accent) { document.documentElement.style.setProperty('--acc', P.accent); document.documentElement.style.setProperty('--acc2', `color-mix(in srgb, ${P.accent} 86%, #000)`); }
  const stage = document.getElementById('stage');
  P.shots.forEach((s, i) => {
    const el = s.el = $('shot ' + (s.type || ''), stage);
    el.style.display = 'block';                    // нужен для замера ширины текста
    if (s.type === 'cards') { el.classList.add('dark'); cards(el, s); }
    else if (s.type === 'end') endcard(el, s);
    else { s.img = new Image(); el.append(s.img); $('shade', el); }
    s.txt = $('layer', el);
    (P.text || []).filter(c => c.s >= s.s - 1e-6 && c.s < s.e - 1e-6).forEach(c => caption(s.txt, c));
    if (s.checks) {
      const b = $('checks', s.txt); blurIn(b, s.checks[0].t - .1, { y: 40 });
      s.checks.forEach(c => { const d = $('', b, check + `<span>${esc(c.text)}</span>`); popIn(d.firstChild, c.t + .15); blurIn(d.lastChild, c.t, { y: 0 }); });
    }
  });
  // плашка этапа живёт через склейки, гаснет вместе с последним кадром
  (P.steps || []).forEach(c => {
    const e = $('step', stage, `<em>${esc(c.n)}</em>${esc(c.text)}`);
    blurIn(e, c.s, { base: 'translateX(-50%) rotate(-2deg)', y: 40 });
    upd.push(t => { if (t >= c.e) e.style.opacity = 0; else { const k = cl((t - c.e + OUT) / OUT); if (k) { e.style.filter = `blur(${k * 18}px)`; e.style.opacity = 1 - k * .5; } } });
  });
}
function cards(el, s) {
  const n = s.items.length, W = n === 2 ? 440 : 336, H = W * 1.76, gap = (1010 - W * n) / Math.max(1, n - 1), y0 = s.y ?? 640;
  s.items.forEach((c, i) => {
    const rot = n === 1 ? 0 : (i / (n - 1) - .5) * 8, x = n === 1 ? 372 : 35 + i * (W + gap), dy = i % 2 ? 0 : 26 + i * 10;
    const e = $('card', el), g = $('tag', el, esc(c.label || ''));
    Object.assign(e.style, { left: x + 'px', top: y0 + dy + 'px', width: W + 'px', height: H + 'px' });
    c.img = new Image(); e.append(c.img);
    blurIn(e, c.t, { base: `rotate(${rot}deg)`, y: 50, dur: .4 });
    Object.assign(g.style, { left: x + W / 2 - (n > 1 ? 80 : 50) + 'px', top: y0 + dy + H + 26 + 'px' });
    if (c.label) popIn(g, c.t + .15, `rotate(${rot}deg)`); else g.remove();
  });
}
function endcard(el, s) {
  const L = $('logo', el); L.style.top = (s.logo ? 300 : 520) + 'px';
  if (s.logo) { const m = new Image(); m.className = 'mk'; m.src = s.logo; L.append(m); s.wait = m; }
  if (s.name) {
    const n = $('met', L, esc(s.name)); n.style.marginTop = '40px'; fit(n, n, s.logo ? 104 : 150, 820);
    upd.push(t => { const p = 50 - 45 * Math.cos((t - s.s) * .9); n.style.backgroundImage = `linear-gradient(105deg,#8d8f90 ${p - 45}%,#fff ${p}%,#9a9c9d ${p + 45}%)`; });
  }
  blurIn(L, s.s + .15, { y: 0, sc: .2, dur: .5 });
  const y = s.y ?? 1020;
  if (s.small) { const e = $('small', el, esc(s.small.text)); e.style.top = y + 'px'; e.style.opacity = .85; blurIn(e, s.small.t); }
  if (s.word) big(el, { text: `*${s.word.text}*`, t: s.word.t }, y + 58, 122);
  if (s.italic) { const e = $('it', el, esc(s.italic.text)); e.style.top = y + 208 + 'px'; blurIn(e, s.italic.t, { y: 14 }); }
  if (s.word && s.small && s.input !== false) {
    const b = $('inp', el, `<u></u><span></span><svg viewBox="0 0 94 94"><circle cx="47" cy="47" r="47" fill="var(--acc)"/><path d="M47 63V32M34 45l13-13 13 13" fill="none" stroke="#111" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></svg>`);
    b.style.top = y + 350 + 'px'; blurIn(b, s.small.t, { y: 60, sc: .1 });
    const send = (s.italic?.t ?? s.word.t + .6) + .35, w = s.word.text.replace(/[.!?]/g, '');
    upd.push(t => { b.children[1].textContent = w.slice(0, Math.max(0, Math.ceil((t - s.word.t) / .07))); });
    popIn(b.lastChild, send);
  }
}
const load = (img, src) => img.dataset.s === src ? null : (img.dataset.s = src, img.src = src, img.decode());
const frame = (o, t, t0) => `${o.dir}/${String(cl(Math.round((t - t0) * 30), 0, o.count - 1) + 1).padStart(4, '0')}.jpg`;

window.render = async t => {
  t += 1e-4;
  const last = P.shots.length - 1, wait = [];
  let i = P.shots.findIndex(s => t < s.e); if (i < 0) i = last;
  P.shots.forEach((s, k) => s.el.style.display = k === i ? 'block' : 'none');
  const s = P.shots[i], nx = P.shots[i + 1];
  upd.forEach(f => f(t));
  if (s.img) {
    wait.push(load(s.img, frame(s, t, s.s)));
    const [a, b] = s.zoom || [1, 1.05], k = (t - s.s) / (s.e - s.s);
    s.img.style.transform = `scale(${a + (b - a) * k})`;
  }
  (s.items || []).forEach(c => wait.push(load(c.img, frame(c, t, s.s))));
  if (s.wait) wait.push(s.wait.decode());
  // мягкий переход: кадр вместе с текстом уходит в размытие и наезд, следующий выходит из размытия
  const o = nx?.trans === 'blur' ? cl((t - s.e + OUT) / OUT) : 0, n = s.trans === 'blur' && i ? 1 - out3((t - s.s) / IN) : 0;
  const z = o * o + n;
  s.el.style.filter = z > .01 ? `blur(${z * 24}px)` : '';
  s.el.style.transform = `scale(${1 + .06 * o * o + .05 * n})`;
  await Promise.all(wait);
};
