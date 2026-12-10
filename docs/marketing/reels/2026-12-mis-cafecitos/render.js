const { chromium } = require('playwright')
const { spawn } = require('child_process')
;(async () => {
  const story = process.argv.includes('--story'), args = process.argv.slice(2).filter((a) => a !== '--story')
  const out = args[0] || require('path').join(__dirname, story ? 'historia-mis-cafecitos.mp4' : 'reel-mis-cafecitos.mp4'), FPS = 30
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1080, height: 1920 } })
  p.on('pageerror', e => console.log('ERR', e.message))
  await p.goto('file://' + require('path').join(__dirname, 'reel.html') + '?render' + (story ? '&story' : ''))
  await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(800)
  const dur = await p.evaluate(() => window.DURATION)
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'slow', '-crf', '18', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] })
  const N = Math.round(dur * FPS)
  for (let i = 0; i < N; i++) {
    await p.evaluate(t => window.seek(t), i / FPS)
    const buf = await p.screenshot({ type: 'jpeg', quality: 95 })
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r))
    if (i % 150 === 0) console.log('frame', i, '/', N)
  }
  ff.stdin.end(); await new Promise(r => ff.on('close', r)); await b.close(); console.log('done')
})()
