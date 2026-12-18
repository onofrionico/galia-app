// Sonido de comanda nueva con Web Audio (sin archivos). El navegador solo deja sonar después de un toque:
// la pantalla arranca con "Tocá para empezar" y ahí se crea el contexto.
let context = null

export function enableSound() {
  const AudioContext = globalThis.AudioContext || globalThis.webkitAudioContext
  if (!AudioContext) return
  if (!context) context = new AudioContext()
  if (context.state === 'suspended') context.resume().catch(() => {})
}

export function beep() {
  if (!context) return
  const start = context.currentTime
  ;[0, 0.22].forEach((delay) => {
    const oscillator = context.createOscillator()
    const gain = context.createGain()
    oscillator.type = 'sine'
    oscillator.frequency.value = 880
    gain.gain.setValueAtTime(0.0001, start + delay)
    gain.gain.exponentialRampToValueAtTime(0.4, start + delay + 0.02)
    gain.gain.exponentialRampToValueAtTime(0.0001, start + delay + 0.18)
    oscillator.connect(gain).connect(context.destination)
    oscillator.start(start + delay)
    oscillator.stop(start + delay + 0.2)
  })
}
