// node render.mjs stills 1 4.5 10  -> work/stills/*.jpg (проверка)
// node render.mjs full [файл.mp4] [сек]  -> готовый ролик (или только первые N секунд), по умолчанию out/video.mp4
import puppeteer from 'puppeteer-core';
import fs from 'fs'; import path from 'path'; import crypto from 'crypto';
import { execFileSync, spawn } from 'child_process';

const [mode = 'stills', ...args] = process.argv.slice(2);
const FPS = 30, PAGES = +(process.env.PAGES || 3), PLAN = process.env.PLAN || 'plan.json';
const P = JSON.parse(fs.readFileSync(PLAN, 'utf8'));
const DUR = Math.min(P.scenes.at(-1).e, mode === 'full' && args[1] ? +args[1] : 1e9);
const die = m => { console.error('Ошибка в плане: ' + m); process.exit(1); };
const ff = a => execFileSync('ffmpeg', ['-v', 'error', '-y', ...a], { stdio: ['ignore', 'ignore', 'inherit'] });

// --- проверка плана
if (P.scenes[0].s !== 0) die('первая сцена должна начинаться с 0');
const TYPES = ['card', 'phone', 'list', 'window', 'wave', 'laptop', 'float', 'number', 'html'];
P.scenes.forEach((s, i) => {
  if (!(s.e > s.s)) die(`сцена ${i + 1}: конец раньше начала`);
  if (i && Math.abs(s.s - P.scenes[i - 1].e) > 1e-6) die(`дырка или наложение между сценами ${i} и ${i + 1}`);
  if (s.trans && !['scroll', 'circle', 'shrink', 'cut'].includes(s.trans)) die(`сцена ${i + 1}: нет перехода ${s.trans}`);
  if (s.trans === 'shrink' && !(i && s.items?.some(o => o.type === 'laptop' && !o.src))) die(`сцена ${i + 1}: для shrink нужен laptop без src`);
  for (const o of s.items || []) {
    if (!TYPES.includes(o.type)) die(`сцена ${i + 1}: нет предмета ${o.type}`);
    if (![o.x, o.y, o.w].every(Number.isFinite)) die(`сцена ${i + 1}, ${o.type}: нужны x, y, w`);
  }
  for (const b of s.text || []) for (const [w, t] of [...(b.top || []), ...(b.big || []), ...(b.bottom || [])])
    if (!(t >= s.s - .15 && t < s.e)) die(`сцена ${i + 1}: слово «${w}» (${t}) вне сцены ${s.s}–${s.e}`);
});

// --- нарезка исходников в кадры под размер предмета (повторно не режет, если ничего не менялось)
const isImg = f => /\.(jpe?g|png|webp)$/i.test(f);
function prep(o, len, W, ratio, still) {
  const [ra, rb] = ratio.split(':').map(Number); W = Math.round(W / 2) * 2; const H = Math.round(W * rb / ra / 2) * 2;
  if (!fs.existsSync(o.src)) die('нет файла ' + o.src);
  const n = isImg(o.src) || still ? 1 : Math.ceil(len * FPS) + 1, sp = o.speed || 1, z = o.crop || 1;
  const key = crypto.createHash('md5').update(JSON.stringify([o.src, fs.statSync(o.src).mtimeMs, o.from, sp, o.cx, o.cy, z, n, W, H])).digest('hex').slice(0, 10);
  o.dir = 'work/fr/' + key;
  if (!fs.existsSync(o.dir + '/ok')) {
    fs.mkdirSync(o.dir, { recursive: true });
    const trc = isImg(o.src) ? '' : execFileSync('ffprobe', ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=color_transfer', '-of', 'csv=p=0', o.src]).toString();
    const hdr = /arib-std-b67|smpte2084/.test(trc) ? 'zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,' : '';
    const vf = `${isImg(o.src) ? '' : `setpts=(PTS-STARTPTS)/${sp},fps=${FPS},`}${hdr}crop='min(iw,ih*${ra}/${rb})/${z}':'min(ih,iw*${rb}/${ra})/${z}':(iw-ow)*${o.cx ?? .5}:(ih-oh)*${o.cy ?? .5},scale=${W}:${H}:flags=lanczos`;
    ff([...(o.from && !isImg(o.src) ? ['-ss', String(o.from)] : []), '-i', o.src, '-vf', vf, '-frames:v', String(n), '-q:v', '2', o.dir + '/%04d.jpg']);
    fs.writeFileSync(o.dir + '/ok', '');
  }
  o.count = fs.readdirSync(o.dir).length - 1;
  if (!o.count) die(`${o.src}: с секунды ${o.from} нет кадров`);
  if (o.count < n - 2) console.warn(`Внимание: ${o.src} короче, чем нужно (${(o.count / FPS).toFixed(1)} из ${len.toFixed(1)} с) — конец замрёт`);
}
P.scenes.forEach((s, i) => (s.items || []).forEach(o => {
  if (o.type === 'float') { if (!fs.existsSync(o.src)) die('нет файла ' + o.src); return; }
  const len = s.e - s.s + .6, go = (m, W, r) => { m.t0 = s.s - (i ? .12 : 0); prep(m, len, W, r); };
  if (o.drop) go(o.drop, o.drop.w || 270, o.drop.ratio || '3:4');
  if (o.grid) o.grid = o.grid.map(g => { const m = typeof g === 'string' ? { src: g } : g; prep(m, 0, 260, '1:1', true); return m; });
  if (o.src) go(o, o.type === 'laptop' ? 300 : o.w, o.type === 'laptop' ? '9:16' : o.type === 'phone' ? `${o.w}:${o.h || Math.round(o.w * 1.55)}` : o.type === 'window' ? `${o.w - 100}:${o.dropH || 460}` : o.ratio || '3:4');
}));
P.scenes.forEach(s => (s.text || []).forEach(b => { if (b.icon && !fs.existsSync(b.icon)) die('нет файла ' + b.icon); }));

const CHROME = ['/usr/bin/google-chrome', '/opt/pw-browsers/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(f => fs.existsSync(f));
if (!CHROME) { console.error('Не нашёл Google Chrome.'); process.exit(1); }
const browsers = [];
const launch = () => puppeteer.launch({ headless: true, executablePath: CHROME, args: ['--no-sandbox', '--allow-file-access-from-files', '--font-render-hinting=none'] });
// отдельный Chrome на каждую страницу: так рендер идёт на всех ядрах
const open = async () => {
  const browser = await launch(); browsers.push(browser);
  const p = await browser.newPage(); await p.setViewport({ width: 1080, height: 1920 });
  p.on('pageerror', e => console.error('Ошибка на странице:', e.message));
  await p.goto('file://' + path.resolve('video.html'));
  await p.evaluate(async plan => { await Promise.all([document.fonts.load('600 50px Inter', 'Әқ'), ...['800', 'italic 300', '500'].map(w => document.fonts.load(w + ' 50px Mont', 'AжӘқ'))]); build(plan); await Promise.all([...document.images].map(i => i.decode().catch(() => {}))); }, P);
  return p;
};
const shot = async (p, t) => { await p.evaluate(t => render(t), t); return p.screenshot({ type: 'jpeg', quality: 93, optimizeForSpeed: true }); };

if (mode === 'stills') {
  fs.mkdirSync('work/stills', { recursive: true });
  const p = await open();
  for (const t of args) fs.writeFileSync(`work/stills/${t}.jpg`, await shot(p, +t));
  console.log('Кадры в work/stills/');
} else {
  const file = args[0] || 'out/video.mp4'; fs.mkdirSync(path.dirname(file), { recursive: true });
  const n = Math.round(DUR * FPS), pages = await Promise.all(Array.from({ length: PAGES }, open));
  // звук: голос + тихая музыка, которая приседает под голос + короткие звуки
  const inp = [], flt = [], mix = []; let k = 1;
  if (P.voice) {
    inp.push('-i', P.voice); flt.push(`[${k++}:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur=${DUR},atrim=0:${DUR}${P.music ? ",asplit[v][vk]" : "[v]"}`); mix.push('[v]');
    if (P.music) { inp.push('-stream_loop', '-1', '-i', P.music); flt.push(`[${k++}:a]aresample=48000,volume=${P.musicVol ?? .22}[m0];[m0][vk]sidechaincompress=threshold=0.03:ratio=5:attack=30:release=350,afade=t=out:st=${DUR - 1.2}:d=1.2[m]`); mix.push('[m]'); }

  } else if (P.music) { inp.push('-stream_loop', '-1', '-i', P.music); flt.push(`[${k++}:a]afade=t=out:st=${DUR - 1.2}:d=1.2[m]`); mix.push('[m]'); }
  const sfx = [];
  if (P.sfx !== false) {
    P.scenes.forEach((s, i) => {
      if (i && s.trans !== 'cut') sfx.push([s.s - .16, 'whoosh', .13]);
      for (const b of s.text || []) if (b.big) sfx.push([b.big[0][1], 'pop', .07]);
      for (const o of s.items || []) {
        if (o.t != null && o.type !== 'number') sfx.push([o.t, 'pop', .1]);
        (o.rows || []).forEach(r => sfx.push([r.done || r.t, 'click', .13])); (o.checks || []).forEach(r => sfx.push([r.t, 'click', .13]));
        (o.chat || []).forEach(r => sfx.push([r.t, 'pop', .1]));
        if (o.type === 'wave') sfx.push([o.cut, 'click', .2]); if (o.drop) sfx.push([o.drop.t + (o.drop.dur || .6), 'thud', .12]);
        for (const k of ['label', 'ring', 'note']) if (o[k]?.t != null) sfx.push([o[k].t, 'click', .13]);
      }
    });
  }
  sfx.forEach(([t, name, v]) => { inp.push('-i', `a/sfx/${name}.wav`); flt.push(`[${k}:a]aresample=48000,adelay=${Math.max(0, Math.round(t * 1000))}:all=1,volume=${v}[s${k}]`); mix.push(`[s${k++}]`); });
  if (mix.length) flt.push(`${mix.join('')}amix=inputs=${mix.length}:normalize=0:duration=longest,atrim=0:${DUR},loudnorm=I=-14:TP=-1.5,aresample=48000[a]`);
  const enc = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(FPS), '-i', '-', ...inp,
    ...(mix.length ? ['-filter_complex', flt.join(';'), '-map', '0:v', '-map', '[a]', '-c:a', 'aac', '-b:a', '192k'] : []),
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-t', String(DUR), '-movflags', '+faststart', file], { stdio: ['pipe', 'ignore', 'inherit'] });
  const done = new Promise((ok, no) => enc.on('close', c => c ? no(new Error('ffmpeg: код ' + c)) : ok()));
  for (let i = 0; i < n; i += PAGES) {
    const b = await Promise.all(pages.slice(0, n - i).map((p, j) => shot(p, (i + j) / FPS)));
    for (const x of b) if (!enc.stdin.write(x)) await new Promise(r => enc.stdin.once('drain', r));
    if (i % 120 === 0) console.log(`${Math.round(i / n * 100)}%`);
  }
  enc.stdin.end(); await done;
  console.log(`Готово: ${file}, ${DUR.toFixed(1)} с, ${(fs.statSync(file).size / 1e6).toFixed(1)} МБ`);
}
await Promise.all(browsers.map(b => b.close()));
