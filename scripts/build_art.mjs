// Draws the still parts of the profile in the website's style: the opening willow (with the
// website's own code), the section titles, now, the stack and the architectures. Run it by hand when the website changes:
//
//   node scripts/build_art.mjs ../portfolio-site-c
//
// A README cannot run scripts, so the wind is a strip of frames that CSS moves one step at a time.
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, '..', 'assets');
const site = resolve(process.argv[2] || join(here, '..', '..', 'portfolio-site-c'));

const bundle = join(here, '..', '.cache', 'site.mjs');
createRequire(join(site, 'package.json'))('esbuild').buildSync({
  stdin: {
    contents: `export * from './src/lib/willow'; export * from './src/lib/palette';
      export { fbm, smoothstep, lattice } from './src/lib/nebula'; export { clearingMask } from './src/lib/clearings';
      export { profile } from './src/data/content';`,
    resolveDir: site,
  },
  bundle: true, format: 'esm', platform: 'node', outfile: bundle, logLevel: 'error',
});
const S = await import(pathToFileURL(bundle));

const font = (name) => readFileSync(join(here, 'fonts', `${name}.woff2`)).toString('base64');
const MONO = `@font-face{font-family:M;src:url(data:font/woff2;base64,${font('mono')})}`;
const TITLE = `@font-face{font-family:P;src:url(data:font/woff2;base64,${font('pixelta')})}`;
const TYPE = '.m{font-family:M,ui-monospace,Menlo,Consolas,monospace}.p{font-family:P,ui-monospace,monospace}';

// The tokens of the website's global.css.
const THEMES = {
  dark: { ...S.PALETTE.dark, bg: '#000000', ink: '#d6d3cc', dim: '#aeaca6', faint: '#8f8e89', square: '#56554f' },
  light: { ...S.PALETTE.light, bg: '#f4f2ec', ink: '#15171a', dim: '#4a5059', faint: '#5f656e', square: '#9b9a97' },
};

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const hex = (c) => `#${c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('')}`;
const r1 = (v) => Math.round(v * 10) / 10;
const wrap = (text, width) => text.split(' ').reduce((lines, word) => {
  const last = lines[lines.length - 1];
  if (last && `${last} ${word}`.length <= width) lines[lines.length - 1] = `${last} ${word}`;
  else lines.push(word);
  return lines;
}, []);
const svg = (w, h, label, css, body) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(label)}"><title>${esc(label)}</title><style>${css}</style>${body}</svg>\n`;
const save = (name, theme, text) => {
  mkdirSync(join(out, theme), { recursive: true });
  writeFileSync(join(out, theme, `${name}.svg`), text);
  console.log(`${theme}/${name}.svg`.padEnd(38), `${(text.length / 1024).toFixed(0)} KB`);
};

/* ------------------------------------------------------------- opening --- */
const CELL = { w: 4.6, h: 8.7, font: 4.6 / 0.6 };
const FRAMES = 48; // of the 12 s loop of the wind
const COLOURS = 22; // near tones share one

/** Few colours out of many: the closest pair becomes one, weighted by how much it is used. */
function reduce(used, limit) {
  const groups = [...used].map(([key, n]) => ({ keys: [key], n, c: S.rgb(key) }));
  while (groups.length > limit) {
    let best = [Infinity, 0, 1];
    for (let a = 0; a < groups.length; a++) {
      for (let b = a + 1; b < groups.length; b++) {
        const [A, B] = [groups[a], groups[b]];
        const d = A.c.reduce((s, v, i) => s + (v - B.c[i]) ** 2, 0) * ((A.n * B.n) / (A.n + B.n));
        if (d < best[0]) best = [d, a, b];
      }
    }
    const [A, B] = [groups[best[1]], groups[best[2]]];
    groups.splice(best[2], 1);
    groups[best[1]] = { keys: [...A.keys, ...B.keys], n: A.n + B.n, c: A.c.map((v, i) => (v * A.n + B.c[i] * B.n) / (A.n + B.n)) };
  }
  return groups;
}

/** One line of text per row: neighbours of one colour travel together, and blanks belong to anybody. */
function textRows(cols, rows, at, top = 0) {
  let text = '';
  for (let y = 0; y < rows; y++) {
    const runs = [];
    let blanks = 0;
    for (let x = 0; x < cols; x++) {
      const cell = at(y * cols + x);
      if (!cell) { blanks++; continue; }
      const last = runs[runs.length - 1];
      const gap = ' '.repeat(runs.length ? blanks : 0);
      if (last && last.cls === cell[1]) last.s += gap + cell[0];
      else runs.push({ cls: cell[1], s: gap + cell[0], x });
      blanks = 0;
    }
    if (!runs.length) continue;
    const spans = runs.map((run) => `<tspan class="${run.cls}">${esc(run.s)}</tspan>`).join('');
    text += `<text x="${r1(runs[0].x * CELL.w)}" y="${r1(top + (y + 0.78) * CELL.h)}">${spans}</text>`;
  }
  return text;
}

/** Quiet clouds and a few stars, where the tree never reaches. */
function skyLayer(cols, horizon, t, theme, mask) {
  const clouds = new Map();
  const stars = new Map();
  for (let y = 0; y < horizon; y++) {
    for (let x = 0; x < cols; x++) {
      const i = y * cols + x;
      if (mask[i] < 0.5) continue;
      const u = x / 24 + 4.6;
      const v = (y * 2) / 24 + 1.4;
      const qx = S.fbm(u + 1.7, v + 9.2, 2);
      const qy = S.fbm(u + 8.3, v + 2.8, 2);
      const d = S.smoothstep(0.52, 0.86, S.fbm(u + 3.2 * qx, v + 3.2 * qy, 4)) * (1 - S.smoothstep(0.1, 0.7, y / horizon));
      if (d > 0.07) clouds.set(i, ['.,:;~-=/'[Math.min(7, Math.floor(d * 9))], d > 0.34 ? 'n2' : 'n1']);
      else if (S.lattice(x * 7 + 3, y * 13 + 5) > 0.9935) stars.set(i, ['*', `s${(x + y) % 3}`]);
    }
  }
  const tones = theme === 'dark' ? ['#222936', '#36425a'] : ['#d6d6d0', '#c0c5c8'];
  const css = `.n1{fill:${tones[0]}}.n2{fill:${tones[1]}}.s0,.s1,.s2{fill:${t.frost};animation:tw 5s ease-in-out infinite}.s1{animation-delay:-1.7s}.s2{animation-delay:-3.1s}@keyframes tw{50%{opacity:.25}}`;
  return { clouds, stars, css };
}

function opening(name, themeName, { width, cols, rows, crop, copy, blocks }) {
  const t = THEMES[themeName];
  const shown = rows - crop; // the lawn is deeper than the picture, so the tree can be larger
  const H = Math.round(shown * CELL.h);
  // The tree opens around the copy, and no loose tips stay on the far side of it.
  const open = S.clearingMask(blocks.map(([x0, y0, x1, y1]) => ({ x0: x0 / CELL.w - 2, x1: x1 / CELL.w + 2, y0: y0 / CELL.h - 1, y1: y1 / CELL.h + 1 })));
  const mask = new Float32Array(cols * rows);
  const left = Math.min(...blocks.map((b) => b[0])) / CELL.w;
  const [top, bottom] = [Math.min(...blocks.map((b) => b[1])) / CELL.h, Math.max(...blocks.map((b) => b[3])) / CELL.h];
  for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) mask[y * cols + x] = x < left && y > top && y < bottom ? 0 : open(x, y);

  const scene = S.createWillowScene(cols, rows, CELL.h / CELL.w, S.growWillow());
  const back = S.rgb(t.bg);
  const flat = S.willowSwatches(S.WILLOW_PALETTES[themeName]).map((s) => s.fg.map((v, i) => Math.min(255, (back[i] + (v - back[i]) * s.a) * (themeName === 'dark' ? 1.3 : 1))));
  const ground = Math.floor(S.SCENE.horizon * scene.view.ky + scene.view.oy);
  const fade = (y) => (y <= ground ? 1 : Math.max(0, 1 - ((y - ground) / (shown - ground)) ** 1.6)); // the lawn ends before the edge
  const used = new Map();
  const frames = Array.from({ length: FRAMES }, (_, f) => {
    const g = new Uint8Array(cols * rows);
    const s = new Uint8Array(cols * rows);
    S.renderWillow(scene, (f / FRAMES) * S.LOOP_S, g, s, mask);
    return Array.from(g, (glyph, i) => {
      if (!glyph) return null;
      const k = Math.round(fade(Math.floor(i / cols)) * 5) / 5;
      if (!k) return null;
      const c = hex(flat[s[i]].map((v, j) => back[j] + (v - back[j]) * k));
      used.set(c, (used.get(c) || 0) + 1);
      return [S.WILLOW_GLYPHS[glyph], c];
    });
  });
  const groups = reduce(used, COLOURS);
  const cls = new Map();
  groups.forEach((g, i) => g.keys.forEach((k) => cls.set(k, `c${i.toString(36)}`)));
  // Cells that never change are written once, outside the strip.
  const still = frames[0].map((c, i) => (c && frames.every((f) => f[i] && f[i][0] === c[0] && cls.get(f[i][1]) === cls.get(c[1])) ? [c[0], cls.get(c[1])] : null));
  const busy = frames[0].map((_, i) => frames.some((f) => f[i]));
  const sky = skyLayer(cols, ground - 1, t, themeName, mask);
  const free = (from) => (i) => (busy[i] ? null : from.get(i));
  const strip = frames.map((f, n) => textRows(cols, rows, (i) => (f[i] && !still[i] ? [f[i][0], cls.get(f[i][1])] : null), n * H)).join('');
  const css = `${MONO}${TITLE}${TYPE}.a{font:${CELL.font.toFixed(3)}px M,ui-monospace,Menlo,Consolas,monospace}text{white-space:pre}`
    + groups.map((g, i) => `.c${i.toString(36)}{fill:${hex(g.c)}}`).join('') + sky.css
    + `.w{animation:w ${S.LOOP_S}s steps(${FRAMES}) infinite}@keyframes w{to{transform:translateY(-${FRAMES * H}px)}}.k{animation:k 1.1s steps(1) infinite}@keyframes k{50%{opacity:0}}`
    + '@media (prefers-reduced-motion:reduce){.w,.k,.s0,.s1,.s2{animation:none}}';
  const body = `<rect width="${width}" height="${H}" fill="${t.bg}"/><g class="a" aria-hidden="true">${textRows(cols, rows, free(sky.clouds))}${textRows(cols, rows, free(sky.stars))}${textRows(cols, rows, (i) => still[i])}<g class="w">${strip}</g></g>${copy(t)}`;
  save(name, themeName, svg(width, H, `${S.profile.name}. ${S.profile.role}. ${S.profile.summary}`, css, body));
}

const lines = (list, x, y, step, size, fill, cls = 'm') => list.map((s, i) => `<text x="${r1(x)}" y="${y + i * step}" class="${cls}" font-size="${size}" fill="${fill}">${esc(s)}</text>`).join('');
const [first, ...rest] = S.profile.name.toUpperCase().split(' ');
const role = `> ${S.profile.role.toUpperCase()}`;

function wideCopy(t) {
  return lines([first, rest.join(' ')], 30, 118, 56, 64, t.ink, 'p')
    + lines([role], 30, 212, 0, 11.5, t.blue) + lines(['_'], 30 + (role.length + 1) * 6.9, 212, 0, 11.5, t.blue, 'm k')
    + lines(wrap(S.profile.summary, 40), 30, 242, 21, 14, t.ink)
    + lines(wrap(S.profile.proof, 50), 30, 312, 17, 11, t.dim)
    + `<rect x="30" y="373" width="7" height="7" fill="${t.green}"/>${lines([S.profile.status], 45, 380, 0, 11, t.dim)}`;
}
function tallCopy(t) {
  return lines([first, rest.join(' ')], 20, 66, 54, 62, t.ink, 'p')
    + lines([role], 20, 156, 0, 11.5, t.blue)
    + lines(wrap(S.profile.summary, 40), 20, 186, 22, 14.5, t.ink)
    + `<rect x="20" y="254" width="8" height="8" fill="${t.green}"/>${lines([S.profile.status], 36, 262, 0, 12, t.dim)}`;
}

/* ------------------------------------------------------------ sections --- */
const NOW = [
  ['location', 'Guadalajara, MX'],
  ['building', 'MultiView IoT intrusion detection · local multi-agent second brain'],
  ['exploring', 'hybrid retrieval · parallel GPU systems · cloud-native pipelines'],
  ['offline', 'gaming · reading · music'],
];
const STACK = [
  ['languages', 'blue', 'Python · TypeScript · JavaScript · Java · C++ · SQL · Bash · MATLAB'],
  ['ml & data', 'amber', 'scikit-learn · NumPy · Pandas · Mask R-CNN · RAG'],
  ['web & mobile', 'green', 'React · Next.js · React Native · Vue.js · Spring Boot · Node.js · Flask'],
  ['cloud & devops', 'cream', 'Docker · Kubernetes · OCI DevOps · GitHub Actions · Jenkins · GitLab · Linux'],
  ['databases', 'olive', 'PostgreSQL · Supabase · Oracle Autonomous DB · MariaDB'],
];
const wrapList = (list, width) => wrap(list.replaceAll(' · ', '· '), width).map((l) => l.replaceAll('·', ' ·'));

/** Rows of a name and its list, and on a phone each list goes under its name. */
function table(name, themeName, rows) {
  const t = THEMES[themeName];
  const label = rows.map(([n, , l]) => `${n}: ${l}`).join('. ');
  const square = (x, y, tone) => `<rect x="${x}" y="${y}" width="9" height="9" fill="${t[tone]}"/>`;
  const H = 40 + rows.length * 34;
  save(name, themeName, svg(880, H, label, `${MONO}${TYPE}`, `<rect width="880" height="${H}" fill="${t.bg}"/>${rows.map(([n, tone, list], i) => {
    const y = 42 + i * 34;
    return square(30, y - 9, tone) + lines([n], 50, y, 0, 13, t[tone]) + lines([list], 190, y, 0, 13, t.ink);
  }).join('')}`));
  let y = 14;
  const body = rows.map(([n, tone, list]) => {
    const wrapped = wrapList(list, 42);
    const part = square(20, y + 9, tone) + lines([n], 38, y + 18, 0, 13, t[tone]) + lines(wrapped, 20, y + 39, 19, 13, t.ink);
    y += 39 + wrapped.length * 19;
    return part;
  }).join('');
  save(`${name}-phone`, themeName, svg(396, y + 6, label, `${MONO}${TYPE}`, `<rect width="396" height="${y + 6}" fill="${t.bg}"/>${body}`));
}

// Each line is a list of [text, kind]. Wires (w1, then w2) light up in turn, as data going through.
const SYSTEMS = [
  { title: 'ForgeTask', tag: 'RAG / OCI', tone: 'amber', stack: 'React · Spring Boot · OCI · Docker · Kubernetes', lines: [
    [['[ react ]', 'node'], [' --> ', 'w1'], ['[ java api ]', 'main'], [' --> ', 'w2'], ['[ rag reports ]', 'node']],
    [['                   |', 'w2']],
    [['            [ oci + ci/cd ]', 'sub']]] },
  { title: 'In & Out', tag: 'logistics', tone: 'cream', stack: 'React Native · TypeScript · Supabase', lines: [
    [['donors  ', 'sub'], ['--\\', 'w1']],
    [['drivers ', 'sub'], ['---> ', 'w1'], ['[ live state ]', 'main'], [' --> ', 'w2'], ['vehicle match', 'node']],
    [['admins  ', 'sub'], ['--/', 'w1']]] },
  { title: 'Connect the Schools', tag: '3,000+ schools', tone: 'sky', stack: 'React · Node.js · PostgreSQL', lines: [
    [['schools ', 'node'], ['<--> ', 'w1'], ['[ needs matching ]', 'main'], [' <--> ', 'w2'], ['partners', 'node']],
    [['  3,000+', 'main'], ['         similarity', 'sub']]] },
  { title: 'Hack2Dawn', tag: 'CTF platform', tone: 'green', stack: 'Next.js · React · TailwindCSS · TypeScript', lines: [
    [['web    ', 'sub'], ['--\\', 'w1']],
    [['rev    ', 'sub'], ['---> ', 'w1'], ['exploit', 'node'], [' --> ', 'w2'], ['{ flag }', 'main']],
    [['crypto ', 'sub'], ['--/', 'w1']]] },
];
function architectures(themeName) {
  const t = THEMES[themeName];
  const [w, h] = [438, 186];
  const css = `${MONO}${TITLE}${TYPE}text{white-space:pre}.w1,.w2{fill:${t.faint};animation:f 4.6s ease-in-out infinite}.w2{animation-delay:.8s}@keyframes f{0%,60%,100%{fill:${t.faint}}25%{fill:${t.frost}}}@media (prefers-reduced-motion:reduce){.w1,.w2{animation:none}}`;
  const label = SYSTEMS.map((s) => `${s.title}: ${s.stack}`).join('. ');
  const draw = (name, cols, width, cardW) => {
    const H = Math.ceil(SYSTEMS.length / cols) * (h + 4) - 4;
    const body = SYSTEMS.map((s, i) => {
      const top = 84 + (3 - s.lines.length) * 9;
      const rows = s.lines.map((line, l) => `<text x="20" y="${top + l * 19}" class="m" font-size="12">${line.map(([text, kind]) => (
        kind[0] === 'w' ? `<tspan class="${kind}">${esc(text)}</tspan>` : `<tspan fill="${{ node: t.ink, main: t[s.tone], sub: t.dim }[kind]}">${esc(text)}</tspan>`)).join('')}</text>`).join('');
      return `<g transform="translate(${(i % cols) * (cardW + 4)} ${Math.floor(i / cols) * (h + 4)})"><rect width="${cardW}" height="${h}" fill="${t.bg}"/>${lines([s.title], 20, 44, 0, 30, t.ink, 'p')}<text x="${cardW - 20}" y="42" text-anchor="end" class="m" font-size="11" fill="${t[s.tone]}">${esc(s.tag)}</text>${rows}${lines([s.stack], 20, h - 20, 0, 11.5, t.dim)}</g>`;
    }).join('');
    save(name, themeName, svg(width, H, label, css, body));
  };
  draw('architectures', 2, 880, w);
  draw('architectures-phone', 1, 396, 396);
}
const heading = (text, themeName) => save(`title-${text}`, themeName, svg(330, 48, text, `${TITLE}${TYPE}`, `<text y="37" class="p" font-size="40"><tspan fill="${THEMES[themeName].blue}">// </tspan><tspan fill="${THEMES[themeName].ink}">${text}</tspan></text>`));

for (const theme of ['dark', 'light']) {
  opening('opening', theme, { width: 880, cols: 192, rows: 66, crop: 8, copy: wideCopy, blocks: [[30, 66, 250, 180], [30, 198, 350, 384]] });
  opening('opening-phone', theme, { width: 396, cols: 87, rows: 68, crop: 0, copy: tallCopy, blocks: [[20, 20, 376, 270]] });
  ['now', 'stack', 'telemetry', 'architectures'].forEach((text) => heading(text, theme));
  table('now', theme, NOW.map(([name, list]) => [name, 'blue', list]));
  table('stack', theme, STACK);
  architectures(theme);
}
