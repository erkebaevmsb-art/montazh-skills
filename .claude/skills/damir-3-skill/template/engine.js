// Рисует кадр ролика по plan.json. Все времена — секунды от начала ролика.
const mk = (cls, parent, html = '', tag = 'div') => { const e = document.createElement(tag); e.className = cls; e.innerHTML = html; parent.append(e); return e; };
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a, b, k) => a + (b - a) * k;
const out3 = x => 1 - (1 - cl(x)) ** 3;
const out5 = x => 1 - (1 - cl(x)) ** 5;
const io = x => { x = cl(x); return x < .5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2; };
const pop = x => { x = cl(x); return x === 1 ? 1 : 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2; };
const TICK = '<svg viewBox="0 0 24 24" width="66%"><path d="M5 12.5l4.6 4.6L19 7.5" fill="none" stroke="#fff" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const CURSOR = '<svg viewBox="0 0 40 46"><path d="M5 3v33l8.6-7.6 5.4 13 6.6-2.8-5.4-12.6H32z" fill="#15151d" stroke="#fff" stroke-width="3.4" stroke-linejoin="round"/></svg>';
const PRE = .12, TR = { scroll: .5, circle: .42, shrink: .5, cut: 0 };     // переход: начинается чуть раньше склейки
const SKY = {
  sky: 'linear-gradient(#a9c8f7,#cfe2ff 42%,#bfdcff 72%,#d9eaff)',
  blue: 'linear-gradient(#7fb2f3,#b4d6fd 40%,#d6eafe 75%,#c5dffc)',
  lilac: 'radial-gradient(900px 800px at 18% 26%,#f8f3ff,#f8f3ff00 70%),linear-gradient(165deg,#c5b0ec,#e6d0f6 42%,#fbcfe4 70%,#f6cbe9)',
  peach: 'linear-gradient(#f2cdaf,#fbe0c6 24%,#efd9ee 52%,#cfd0fb)',
  mint: 'linear-gradient(200deg,#b0f0dc,#d3f3f0 26%,#d5e2fd 62%,#bfd0fb)',
  rose: 'linear-gradient(#b7bdf4,#dccff6 32%,#fbd6e6 64%,#ffe0d2)'
};
const BG = ['sky', 'lilac', 'blue', 'peach', 'mint', 'rose'];
let P, stage, scenes = [], frames = [];

// картинка или видео, заранее нарезанное render.mjs в папку o.dir
function media(o, parent, cls = 'm') {
  const e = document.createElement('img'); e.className = cls; parent.append(e);
  if (!o.dir) { e.src = o.src; return () => {}; }
  let last = '';
  const set = t => {
    const n = cl(Math.floor((t - (o.t0 || 0)) * 30 + 1e-3) + 1, 1, o.count), f = `${o.dir}/${String(n).padStart(4, '0')}.jpg`;
    if (f !== last) { last = f; e.src = f; frames.push(e.decode().catch(() => {})); }
  };
  return set;
}
function sky(S, i, root, U) {
  const c = root; c.style.background = SKY[S.bg] || (S.bg ? S.bg : SKY[BG[i % 6]]);
  const flip = i % 2 ? -1 : 1, put = (src, w, x, y, sc, v, op = 1) => {
    const e = mk('puff', c, '', 'img'); e.src = `a/clouds/${src}.webp`; e.style.cssText = `width:${w}px;left:${x}px;top:${y}px;opacity:${op}`;
    U.push(t => { e.style.transform = `translate(${((t - S.s) * v).toFixed(2)}px,0) scaleX(${sc})`; });
  };
  const L = i % 2;
  put('puff' + (1 + i % 3), 760, L ? 610 : -400, L ? 90 : 60, flip, L ? -9 : 9, .95);
  put('puff' + (1 + (i + 1) % 3), 700, L ? -420 : 760, 720, -flip, L ? 7 : -7, .85);
  put('puff' + (1 + (i + 2) % 3), 640, L ? 60 : 520, 1500, flip, -5, .8);
  put('bank' + (1 + i % 2), 1500, -210, 1440, flip, 8);
  put('puff' + (1 + (i + 1) % 3), 900, L ? 480 : -260, 1590, -flip, -10);
}
// --- титры: слова выезжают из-под маски снизу, уходят вверх
function text(b, root, U) {
  const e = mk('tx' + (b.inline ? ' inline' : ''), root), col = b.color === 'ink' ? 'var(--ink)' : b.color && b.color !== 'accent' ? b.color : 'var(--c0)';
  e.style.setProperty('--c', col); e.style.left = (b.x ?? 100) + 'px'; e.style.top = (b.y ?? 1235) + 'px';
  const words = (list, p, dur) => (list || []).forEach(([w, t0]) => {
    const i = mk('w', p, `<i>${esc(w)}</i>`, 'span').firstChild;
    U.push(t => {
      const k = out5((t - t0) / dur), o = b.out ? cl((t - b.out + .14) / .14) : 0;
      i.style.transform = `translateY(${((1 - k) * 128 - o * o * 128).toFixed(2)}%)`; i.style.visibility = t < t0 || o === 1 ? 'hidden' : '';
    });
  });
  const line = c => mk(c, e);
  if (b.top) words(b.top, line('thin'), .36);
  if (b.big) {
    const r = mk('bigrow', e), sz = b.size || (b.inline ? 72 : 190);
    if (b.icon) {
      const g = mk('badge', r, `<img src="${b.icon}">`), t0 = b.iconAt ?? b.big[0][1] - .1;
      U.push(t => { const o = b.out ? cl((t - b.out + .14) / .14) : 0; g.style.transform = `scale(${t < t0 ? 0 : pop((t - t0) / .3) * (1 - o)})`; });
    }
    const g = mk('big', r); if (b.caps !== false) g.style.textTransform = 'uppercase';
    g.style.fontSize = sz + 'px'; words(b.big, g, .4);
    const room = (b.inline ? 950 - (e.firstChild?.offsetWidth || 0) : b.max || 880) - (b.icon ? 148 : 0), w = g.offsetWidth;
    if (w > room) g.style.fontSize = Math.floor(sz * room / w) + 'px';
  }
  if (b.bottom) {
    const l = line('thin bot'), w = l.offsetWidth; words(b.bottom, l, .36);
    // нижняя строка сдвинута вправо от крупного слова
    const W = e.offsetWidth, need = l.offsetWidth; l.style.marginRight = `${-cl(1000 - (b.x ?? 100) - Math.max(W, need), 0, 60)}px`;
  }
}
const chrome = (i, r) => `<div class="bar">${i.icon ? `<img src="${i.icon}">` : ''}${esc(i.title)}</div>`;
// --- предметы. build(o, el, U, S) наполняет el
const ITEM = {
  card(o, e, U, S) {
    const [a, b] = (o.ratio || '3:4').split(':'), c = mk('card sh', e); c.style.height = o.w * b / a + 'px';
    const n = mk('in', c); if (o.src) U.push(media(o, n));
    if (o.title) {
      mk('shade', n); const g = mk('cap2', n, `<b>${esc(o.title.top)}</b>${esc(o.title.bottom)}`); g.style.fontSize = (o.title.size || o.w * .115) + 'px';
      if (o.title.t) U.push(t => { g.style.opacity = cl((t - o.title.t) / .15); });
    }
    if (o.label) { const s = mk('sub', c, esc(o.label.text) + ['left:-9px;top:-9px', 'right:-9px;top:-9px', 'left:-9px;bottom:-9px', 'right:-9px;bottom:-9px'].map(x => `<u style="${x}"></u>`).join('')); const m = c.offsetWidth * .84; if (s.offsetWidth > m) s.style.fontSize = 38 * m / s.offsetWidth + 'px'; U.push(t => { s.style.transform = `translateX(-50%) rotate(-2deg) scale(${t < o.label.t ? 0 : pop((t - o.label.t) / .3)})`; }); }
    if (o.ring) {
      const r = o.ring, W = c.clientWidth, H = c.clientHeight, s = mk('', c);
      s.innerHTML = `<svg class="ring" style="left:0;top:0" width="${W}" height="${H}"><ellipse cx="${W * (r.x ?? .5)}" cy="${H * (r.y ?? .77)}" rx="${W * (r.w ?? .84) / 2}" ry="${H * (r.h ?? .17) / 2}" fill="none" stroke="#f5126e" stroke-width="9" stroke-linecap="round" pathLength="100" stroke-dasharray="100" transform="rotate(-3 ${W / 2} ${H * (r.y ?? .77)})"/></svg>`;
      const el = s.querySelector('ellipse'); U.push(t => { el.style.strokeDashoffset = 100 * (1 - io((t - r.t) / .45)); el.style.opacity = t < r.t ? 0 : 1; });
    }
    if (o.note) { const s = mk('note sh', c, esc(o.note.text)); s.style.left = (o.note.x ?? .55) * 100 + '%'; s.style.top = (o.note.y ?? .84) * 100 + '%'; U.push(t => { s.style.transform = `scale(${t < o.note.t ? 0 : pop((t - o.note.t) / .3)})`; }); }
    if (o.cursor) { const s = mk('cur', c, CURSOR), r = o.cursor; U.push(t => { const k = io((t - r.t) / .45); s.style.left = mix(r.x0 ?? .1, r.x ?? .2, k) * 100 + '%'; s.style.top = mix(r.y0 ?? 1.15, r.y ?? .78, k) * 100 + '%'; s.style.opacity = cl((t - r.t) / .1); }); }
  },
  phone(o, e, U, S) {
    const p = mk('phone sh', e); p.style.height = (o.h || o.w * 1.55) + 'px';
    if (o.src && !o.grid && !o.chat) { U.push(media(o, p, 'fill')); return; }
    mk('hd', p, `<div class="st"><span>${esc(o.time || '9:41')}</span><svg width="84" height="26" viewBox="0 0 84 26"><g fill="#17171c"><rect y="16" width="6" height="8" rx="2"/><rect x="9" y="11" width="6" height="13" rx="2"/><rect x="18" y="6" width="6" height="18" rx="2"/><rect x="27" y="1" width="6" height="23" rx="2"/><rect x="46" y="6" width="25" height="13" rx="3"/><rect x="77" y="9" width="3" height="7" rx="1.5"/></g><rect x="43" y="3" width="31" height="19" rx="6" fill="none" stroke="#17171c" stroke-width="2"/></svg></div><h3>${esc(o.title)}</h3>`);
    if (o.grid) {
      const g = mk('grid', p), n = o.grid.length;
      for (let k = 0; k < Math.max(21, n); k++) { const m = o.grid[(k + Math.floor(k / n) * 2) % n], d = mk('', g); media(m, d, 'fill')(m.t0 || 0); if (m.len !== '') mk('', d, m.len || `${Math.floor(k * 7 % 3)}:${String(17 + k * 23 % 42).padStart(2, '0')}`, 'span'); }
      U.push(t => { const k = io((t - S.s - (o.scrollAt ?? .1)) / 1.1); g.style.transform = `translateY(${-(o.scroll ?? 1) * k * (o.w / 3) * 2 - (t - S.s) * 5}px)`; });
    }
    if (o.chat) { const g = mk('chat', p); o.chat.forEach(m => { const b = mk(m.me ? 'me' : '', g, esc(m.text), 'p'); U.push(t => { b.style.transform = `scale(${t < m.t ? 0 : pop((t - m.t) / .28)})`; }); }); }
  },
  list(o, e, U) {
    const c = mk('list sh', e, `<h3>${esc(o.title)}</h3>`); if (o.color) c.firstChild.style.color = o.color;
    if (o.h) c.style.minHeight = o.h + 'px';
    o.rows.forEach(r => {
      const d = mk('row', c, `<div class="o"><b>${TICK}</b></div><div><p>${esc(r.text)}</p>${r.sub ? (r.strike ? `<s>${esc(r.sub)}</s>` : `<small>${esc(r.sub)}</small>`) : ''}</div>`), tk = d.querySelector('b'), s = d.querySelector('s');
      U.push(t => {
        const k = t < r.t ? 0 : out3((t - r.t) / .28); d.style.opacity = k; d.style.transform = `translateY(${(1 - k) * 26}px)`;
        tk.style.transform = `scale(${r.done && t >= r.done ? pop((t - r.done) / .28) : 0})`; if (s) s.style.setProperty('--k', out3((t - r.t - .2) / .25));
      });
    });
  },
  window(o, e, U, S) {
    const c = mk('win sh', e, chrome(o) + (o.drop ? '<div class="drop"></div>' : '') + (o.src ? '<div class="drop" style="border:0;overflow:hidden;position:relative"></div>' : '') + '<div class="ask"><span></span><i></i></div><div style="height:44px"></div>');
    if (o.src) U.push(media(o, c.querySelector('.drop'), 'fill'));
    if (o.dropH) c.querySelector('.drop').style.height = o.dropH + 'px';
    const q = o.prompt, sp = c.querySelector('.ask span'), ca = c.querySelector('.ask i');
    if (q) U.push(t => { const n = Math.floor(cl((t - q.t) / (q.dur || q.text.length * .045)) * q.text.length); sp.textContent = q.text.slice(0, n); ca.style.opacity = t % .8 < .5 || (n && n < q.text.length) ? 1 : 0; });
    else c.querySelector('.ask').remove();
    if (o.drop) {
      const d = o.drop, w = d.w || 270, g = mk('dragged', c); g.style.width = w + 'px';
      const [a, b] = (d.ratio || '3:4').split(':'), k0 = mk('card sh', g); k0.style.height = w * b / a + 'px'; U.push(media(d, mk('in', k0)));
      const cu = mk('cur', g, CURSOR); cu.style.left = '62%'; cu.style.top = '74%';
      U.push(t => { const k = io((t - d.t) / (d.dur || .6)); g.style.left = mix(-200, o.w * .24, k) + 'px'; g.style.top = mix(790, 122, k) - Math.sin(k * Math.PI) * 60 + 'px'; g.style.transform = `rotate(${mix(-4, -8, k)}deg) scale(${1 + .06 * Math.sin(k * Math.PI)})`; });
    }
  },
  wave(o, e, U) {
    const c = mk('waves', e), W = o.w, gw = o.gap || 130, bw = (W - gw - 24) / 2;
    const bars = (n, s) => Array.from({ length: n }, (_, k) => `<i style="height:${18 + 100 * Math.abs(Math.sin(k * 1.7 + s) * Math.cos(k * .53 + s))}px"></i>`).join('');
    const n = Math.floor((bw - 50) / 14), A = mk('wv sh', c, bars(n, 1)), G = mk('gap', c), B = mk('wv sh', c, bars(n, 2.4));
    A.style.width = B.style.width = bw + 'px'; G.style.width = gw + 'px'; G.style.left = bw + 12 + 'px';
    U.push(t => {
      const k = t < o.cut ? 0 : pop((t - o.cut) / .35), j = io((t - o.cut - .22) / .35);
      A.style.left = j * (gw + 14) / 2 + 'px'; B.style.left = W - bw - j * (gw + 14) / 2 + 'px'; G.style.transform = `translateY(${-128 * k}px) rotate(${10 * k}deg) scale(${1 - .12 * k})`;
    });
  },
  laptop(o, e, U, S, i) {
    e.classList.add('lap'); e.style.height = '830px';
    const r = mk('r', e, `<div class="base"><div class="keys">${'<i></i>'.repeat(70)}</div><div class="pad"></div></div><div class="edge"></div><div class="lid"><div class="scr">${chrome(o)}<div class="body"></div><div class="slot"></div></div></div>`);
    const z = o.w / 900; r.style.transformOrigin = '0 0'; e.style.width = '900px'; e.style.zoom = z;
    const b = r.querySelector('.body'), slot = r.querySelector('.slot');
    if (o.prompt) mk('q', b, `${o.file ? `<small>${esc(o.file)}</small>` : ''}${esc(o.prompt)}`);
    (o.checks || []).forEach(k => { const d = mk('ck', b, `<b>${TICK}</b>${esc(k.text)}`), t1 = d.firstChild; U.push(t => { d.style.opacity = cl((t - k.t) / .2); t1.style.transform = `scale(${t < k.t ? 0 : pop((t - k.t) / .3)})`; }); });
    if (o.src) U.push(media(o, slot, 'fill'));
    else if (i > 0) {                       // в экране — предыдущая сцена, застывшая на последнем кадре
      const c = scene(P.scenes[i - 1], i - 1, slot, true); c.el.style.transform = 'scale(.2594)';
      let done; U.push(t => { if (!done) { c.draw(P.scenes[i - 1].e - .02); done = 1; } c.el.style.opacity = S.trans === 'shrink' ? cl((t - S.s + PRE - TR.shrink * .82) / .06) : 1; });
      e._slot = slot;
    }
  },
  float(o, e) { e.classList.add('float'); mk('g', e, `<img src="${o.src}">`); mk('', e, `<img src="${o.src}">`).style.position = 'relative'; },
  number(o, e, U) {
    const n = mk('num', e, `<span></span>${o.label ? `<small>${esc(o.label)}</small>` : ''}`), s = n.firstChild; if (o.size) n.style.fontSize = o.size + 'px';
    U.push(t => { const v = mix(o.from0 || 0, o.value, out3((t - (o.t ?? 0)) / (o.dur || .9))); s.textContent = (o.before || '') + v.toFixed(o.dec || 0).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + (o.after || ''); });
  },
  html(o, e) { e.innerHTML = o.html; }
};
function item(o, root, U, S, i, k) {
  const e = mk('it', root); e.style.width = o.w + 'px'; ITEM[o.type](o, e, U, S, i);
  const h = e.offsetHeight * (o.type === 'laptop' ? o.w / 900 : 1), z = o.type === 'laptop' ? 900 / o.w : 1;
  e.style.left = (o.x - o.w / 2) * z + 'px'; e.style.top = (o.y - h / 2) * z + 'px';
  const D = { left: [-900, 0], right: [900, 0], bottom: [0, 900], top: [0, -900] }[o.in], ph = i * 1.3 + k * 2.1;
  U.push(t => {
    const q = o.t == null ? 1 : (t - o.t) / (D ? .5 : .34), a = o.t == null ? 1 : t < o.t ? 0 : D ? out5(q) : pop(q);
    const x = D ? D[0] * (1 - a) : 0, y = (D ? D[1] * (1 - a) : 0) + Math.sin(t * 1.5 + ph) * 7, ou = o.out ? io((t - o.out) / .25) : 0;
    e.style.visibility = (o.t != null && t < o.t) || ou === 1 ? 'hidden' : '';
    const p = o.type === 'laptop' || o.flat ? '' : `perspective(2200px) rotateY(${((o.ry ?? 7) + Math.sin(t * .9 + ph) * 2.2).toFixed(3)}deg) rotateX(${((o.rx ?? 3) + Math.cos(t * .8 + ph) * 1.5).toFixed(3)}deg) `;
    e.style.transform = `translate(${x.toFixed(2)}px,${y.toFixed(2)}px) ${p}rotate(${((o.rot || 0) + Math.sin(t * 1.1 + ph) * .5).toFixed(3)}deg) scale(${(D ? 1 : Math.max(a, 0)) * (1 - ou)})`;
  });
  return e;
}
function scene(S, i, parent, frozen) {
  const el = mk('scene', parent), U = [], bg = mk('sky', el); sky(S, i, bg, U);
  const cam = mk('cam', el), its = (S.items || []).map((o, k) => item(o, cam, U, S, i, k)); (S.text || []).forEach(b => text(b, cam, U));
  // камера: медленный наезд и лёгкий сдвиг всю сцену
  U.push(t => { const k = cl((t - S.s + PRE) / (S.e - S.s + PRE + .3), 0, 1.2); cam.style.transform = `translateY(${-14 * k}px) scale(${1 + .035 * k})`; });
  return { el, slot: its.map(e => e._slot).find(Boolean), draw: t => U.forEach(f => f(t)) };
}
window.build = plan => {
  P = plan; stage = document.getElementById('stage');
  stage.style.setProperty('--c0', P.accent || '#1a3fd6'); stage.style.setProperty('--ink', P.ink || '#15123f');
  scenes = P.scenes.map((S, i) => scene(S, i, stage));
  document.body.insertAdjacentHTML('beforeend', '<svg width="0" height="0" style="position:absolute"><filter id="mb" x="0" width="1" y="-.1" height="1.2"><feGaussianBlur stdDeviation="0 0"/></filter></svg>');
  window.seam = mk('seam', stage, '<img src="a/clouds/bank2.webp" style="top:-60px"><img src="a/clouds/bank1.webp" style="top:60px;transform:scaleX(-1)">');
};
window.render = async t => {
  frames = []; seam.style.display = 'none';
  scenes.forEach(({ el, draw }, i) => {
    const S = P.scenes[i], N = P.scenes[i + 1], a = i ? S.s - PRE : 0, tail = N ? N.s - PRE + TR[N.trans || 'scroll'] : 1e9, end = N && N.trans === 'cut' ? N.s : tail;
    const on = t >= (i && S.trans === 'cut' ? S.s : a) - 1e-6 && t < end - 1e-6; el.style.display = on ? '' : 'none'; if (!on) return;
    el.style.zIndex = i; el.style.transform = el.style.clipPath = el.style.filter = ''; el.style.borderRadius = '';
    draw(t);
    if (i && t < a + TR[S.trans || 'scroll']) {
      const q = (t - a) / TR[S.trans || 'scroll'], tr = S.trans || 'scroll', prev = scenes[i - 1].el;
      if (tr === 'scroll') {
        const k = io(q) , v = (io(q + .03) - io(q - .03)) * 260, y = 1920 * (1 - k);
        el.style.transform = `translateY(${y}px)`; prev.style.transform = `translateY(${y - 1920}px)`;
        seam.style.cssText = `z-index:${i + 1};top:${y - 260}px`;
        document.querySelector('#mb feGaussianBlur').setAttribute('stdDeviation', `0 ${v.toFixed(1)}`);
        const f = v > 1.5 ? 'url(#mb)' : ''; prev.style.filter = el.style.filter = f;
      } else if (tr === 'circle') {
        el.style.clipPath = `circle(${(1650 * cl(q) ** 2.2).toFixed(1)}px at ${S.cx ?? 540}px ${S.cy ?? 1320}px)`;
      } else if (tr === 'shrink' && scenes[i].slot) {
        const r = scenes[i].slot.getBoundingClientRect(), k = io(q), sx = mix(1, r.width / 1080, k), sy = mix(1, r.height / 1920, k);
        prev.style.zIndex = i + 1; prev.style.borderRadius = 70 * k + 'px'; prev.style.transform = `translate(${mix(0, r.left, k)}px,${mix(0, r.top, k)}px) rotate(${3 * k}deg) scale(${sx},${sy})`;
        prev.style.opacity = 1 - cl((q - .88) / .12);
      }
    } else el.style.opacity = '';
  });
  await Promise.all(frames);
};
