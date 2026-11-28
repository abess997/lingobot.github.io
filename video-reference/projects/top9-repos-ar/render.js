// رندر scene.html إلى فيديو: node render.js [--preview 1.2,5,9] [--fps 30] [--out file.mp4]
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path');
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const HERE = __dirname;
fs.writeFileSync(path.join(HERE, 'timeline.js'), 'window.TIMELINE=' + fs.readFileSync(path.join(HERE, 'timeline.json'), 'utf8') + ';');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exitCode = 1; });
  page.on('console', m => { if (m.type() === 'error') console.error('console:', m.text()); });
  await page.goto('file://' + path.join(HERE, 'scene.html'));
  await page.waitForFunction('window.READY === true');
  const dur = await page.evaluate('window.DURATION');
  fs.writeFileSync(path.join(HERE, 'audio', 'sfx.json'), JSON.stringify(await page.evaluate('window.SFX'), null, 0));
  const prev = opt('--preview');
  if (prev) {
    fs.mkdirSync(path.join(HERE, 'preview'), { recursive: true });
    for (const t of prev.split(',').map(Number)) {
      await page.evaluate(t => window.renderAt(t), t);
      await page.screenshot({ path: path.join(HERE, 'preview', `f_${t.toFixed(2)}.jpg`), type: 'jpeg', quality: 85 });
    }
    await browser.close(); return;
  }
  const fps = +opt('--fps', 30), out = opt('--out', path.join(HERE, 'video_silent.mp4'));
  const n = Math.ceil(dur * fps);
  const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-r', String(fps), out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const t0 = Date.now();
  for (let i = 0; i < n; i++) {
    await page.evaluate(t => window.renderAt(t), i / fps);
    const buf = await page.screenshot({ type: 'jpeg', quality: 94 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (i % 150 === 0) console.log(`frame ${i}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  ff.stdin.end();
  await new Promise(r => ff.on('close', r));
  await browser.close();
  console.log('done', out, n, 'frames');
})();
