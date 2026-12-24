// node render.mjs stills 1 4.5 10  -> work/stills/*.jpg (проверка)
// node render.mjs full [файл.mp4] [сек]  -> готовый ролик (или только первые N секунд), по умолчанию out/video.mp4
import puppeteer from 'puppeteer-core';
import fs from 'fs'; import path from 'path'; import crypto from 'crypto';
import { execFileSync, spawn } from 'child_process';

const [mode = 'stills', ...args] = process.argv.slice(2);
const FPS = 30, PAGES = +(process.env.PAGES || 3), PLAN = process.env.PLAN || 'plan.json';
const P = JSON.parse(fs.readFileSync(PLAN, 'utf8'));
const DUR = Math.min(P.shots.at(-1).e, mode === 'full' && args[1] ? +args[1] : 1e9);
const die = m => { console.error('Ошибка в плане: ' + m); process.exit(1); };
const ff = a => execFileSync('ffmpeg', ['-v', 'error', '-y', ...a], { stdio: ['ignore', 'ignore', 'inherit'] });

// --- проверка плана
if (P.shots[0].s !== 0) die('первый кадр должен начинаться с 0');
P.shots.forEach((s, i) => {
  if (!(s.e > s.s)) die(`кадр ${i + 1}: конец раньше начала`);
  if (i && Math.abs(s.s - P.shots[i - 1].e) > 1e-6) die(`дырка или наложение между кадрами ${i} и ${i + 1}`);
});
for (const c of P.text || []) {
  const s = P.shots.find(s => c.s >= s.s && c.s < s.e); if (!s) die(`текст на ${c.s} с не попал ни в один кадр`);
  for (const t of [...(c.small || []).map(w => w[1]), ...[c.big || []].flat().map(b => b.t)])
    if (t < s.s || t >= s.e) die(`текст с началом ${c.s}: время ${t} вне кадра ${s.s}–${s.e}`);
}

// --- нарезка исходников в кадры 1080x1920 (повторно не режет, если ничего не менялось)
const isImg = f => /\.(jpe?g|png|webp)$/i.test(f);
function prep(o, len) {
  if (!fs.existsSync(o.src)) die('нет файла ' + o.src);
  const n = isImg(o.src) ? 1 : Math.ceil(len * FPS) + 1, sp = o.speed || 1, z = o.crop || 1;
  const key = crypto.createHash('md5').update(JSON.stringify([o.src, fs.statSync(o.src).mtimeMs, o.from, sp, o.x, o.y, z, n, P.grade])).digest('hex').slice(0, 10);
  o.dir = 'work/fr/' + key;
  if (!fs.existsSync(o.dir + '/ok')) {
    fs.mkdirSync(o.dir, { recursive: true });
    const trc = isImg(o.src) ? '' : execFileSync('ffprobe', ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=color_transfer', '-of', 'csv=p=0', o.src]).toString();
    const hdr = /arib-std-b67|smpte2084/.test(trc) ? 'zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,' : '';
    const vf = `${isImg(o.src) ? '' : `setpts=(PTS-STARTPTS)/${sp},fps=${FPS},`}${hdr}crop='min(iw,ih*9/16)/${z}':'min(ih,iw*16/9)/${z}':(iw-ow)*${o.x ?? .5}:(ih-oh)*${o.y ?? .5},scale=1080:1920:flags=lanczos` +
      (P.grade === 'none' ? '' : ',eq=contrast=1.05:saturation=1.06');
    ff([...(o.from && !isImg(o.src) ? ['-ss', String(o.from)] : []), '-i', o.src, '-vf', vf, '-frames:v', String(n), '-q:v', '2', o.dir + '/%04d.jpg']);
    fs.writeFileSync(o.dir + '/ok', '');
  }
  o.count = fs.readdirSync(o.dir).length - 1;
  if (!o.count) die(`${o.src}: с секунды ${o.from} нет кадров`);
  if (o.count < n - 2) console.warn(`Внимание: ${o.src} короче, чем нужно (${(o.count / FPS).toFixed(1)} из ${len.toFixed(1)} с) — конец замрёт`);
}
for (const s of P.shots) { if (s.src) prep(s, s.e - s.s); else if (!s.type) die(`у кадра ${s.s} нет src`); (s.items || []).forEach(c => prep(c, s.e - s.s)); }

const CHROME = ['/usr/bin/google-chrome', '/opt/pw-browsers/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe'].find(f => fs.existsSync(f));
if (!CHROME) { console.error('Не нашёл Google Chrome.'); process.exit(1); }
const browsers = [];
const launch = () => puppeteer.launch({ headless: true, executablePath: CHROME, args: ['--no-sandbox', '--allow-file-access-from-files'] });
// отдельный Chrome на каждую страницу: так рендер идёт на всех ядрах
const open = async () => {
  const browser = await launch(); browsers.push(browser);
  const p = await browser.newPage(); await p.setViewport({ width: 1080, height: 1920 });
  p.on('pageerror', e => console.error('Ошибка на странице:', e.message));
  await p.goto('file://' + path.resolve('video.html'));
  await p.evaluate(async plan => { await Promise.all([document.fonts.load('800 50px Inter', 'Әқ'), document.fonts.load('50px Lora', 'Әқ')]); build(plan); }, P);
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
    P.shots.forEach((s, i) => { if (i && s.trans === 'blur') sfx.push([s.s - .18, 'whoosh', .12]); (s.items || []).forEach(c => sfx.push([c.t, 'pop', .1])); (s.checks || []).forEach(c => sfx.push([c.t + .15, 'click', .14])); if (s.type === 'end') { sfx.push([s.s + .2, 'thud', .14]); if (s.word && s.input !== false) sfx.push([(s.italic?.t ?? s.word.t + .6) + .35, 'ding', .1]); } });
    (P.steps || []).forEach(c => sfx.push([c.s, 'pop', .1]));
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
