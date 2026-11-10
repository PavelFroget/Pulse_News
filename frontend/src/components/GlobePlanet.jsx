import { useEffect, useRef, useState } from 'react'

export default function GlobePlanet({ className = '' }) {
  const canvasRef = useRef(null)
  const isDraggingRef = useRef(false)
  const lastMouseRef = useRef({ x: 0, y: 0 })
  const rotationRef = useRef({ yaw: 0.25, pitch: 0.3 })
  const autoRotate = true
  const [activeSignal, setActiveSignal] = useState('55.75°N 37.61°E [MOSCOW]')

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    let animationId

    const updateSize = () => {
      if (!canvas) return
      const dpr = window.devicePixelRatio || 1
      const rect = canvas.getBoundingClientRect()
      canvas.width = Math.round(rect.width * dpr)
      canvas.height = Math.round(rect.height * dpr)
    }

    updateSize()
    window.addEventListener('resize', updateSize)

    // Denser particle distribution for a large, high-res 1-bit dithered globe (580 points)
    const totalPoints = 580
    const points = []
    const phi = Math.PI * (Math.sqrt(5) - 1)
    for (let i = 0; i < totalPoints; i++) {
      const y = 1 - (i / (totalPoints - 1)) * 2
      const radiusAtY = Math.sqrt(1 - y * y)
      const theta = phi * i
      const x = Math.cos(theta) * radiusAtY
      const z = Math.sin(theta) * radiusAtY
      points.push({ x, y, z, isHot: i % 24 === 0 })
    }

    const hotspots = [
      { lat: '55.75°N', lon: '37.61°E', name: 'MOSCOW' },
      { lat: '40.71°N', lon: '74.00°W', name: 'NEW YORK' },
      { lat: '35.67°N', lon: '139.65°E', name: 'TOKYO' },
      { lat: '51.50°N', lon: '0.12°W', name: 'LONDON' },
      { lat: '39.90°N', lon: '116.40°E', name: 'BEIJING' },
      { lat: '52.52°N', lon: '13.40°E', name: 'BERLIN' },
      { lat: '48.85°N', lon: '2.35°E', name: 'PARIS' },
    ]

    let frameCount = 0

    const render = () => {
      frameCount++
      if (autoRotate && !isDraggingRef.current) {
        rotationRef.current.yaw += 0.0055
      }

      if (frameCount % 180 === 0) {
        const spot = hotspots[Math.floor(Math.random() * hotspots.length)]
        setActiveSignal(`${spot.lat} ${spot.lon} [${spot.name}]`)
      }

      const w = canvas.width
      const h = canvas.height
      const cx = w / 2
      const cy = h / 2
      const globeRadius = Math.min(w, h) * 0.42

      ctx.clearRect(0, 0, w, h)

      ctx.save()

      // Radar Outer horizon ring
      ctx.strokeStyle = 'rgba(213, 255, 50, 0.28)'
      ctx.lineWidth = 1.5
      ctx.beginPath()
      ctx.arc(cx, cy, globeRadius, 0, Math.PI * 2)
      ctx.stroke()

      // Secondary outer calibration ring
      ctx.setLineDash([4, 8])
      ctx.strokeStyle = 'rgba(213, 255, 50, 0.15)'
      ctx.lineWidth = 1.2
      ctx.beginPath()
      ctx.arc(cx, cy, globeRadius + 18, 0, Math.PI * 2)
      ctx.stroke()
      ctx.setLineDash([])

      // Third faint scan guide
      ctx.strokeStyle = 'rgba(213, 255, 50, 0.08)'
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.arc(cx, cy, globeRadius + 32, 0, Math.PI * 2)
      ctx.stroke()

      // Crosshairs & Radar degree ticks
      ctx.strokeStyle = 'rgba(213, 255, 50, 0.55)'
      ctx.lineWidth = 1.5
      ctx.beginPath()
      // North tick
      ctx.moveTo(cx, cy - globeRadius - 12)
      ctx.lineTo(cx, cy - globeRadius + 8)
      // South tick
      ctx.moveTo(cx, cy + globeRadius - 8)
      ctx.lineTo(cx, cy + globeRadius + 12)
      // West tick
      ctx.moveTo(cx - globeRadius - 12, cy)
      ctx.lineTo(cx - globeRadius + 8, cy)
      // East tick
      ctx.moveTo(cx + globeRadius - 8, cy)
      ctx.lineTo(cx + globeRadius + 12, cy)
      ctx.stroke()

      const cosYaw = Math.cos(rotationRef.current.yaw)
      const sinYaw = Math.sin(rotationRef.current.yaw)
      const cosPitch = Math.cos(rotationRef.current.pitch)
      const sinPitch = Math.sin(rotationRef.current.pitch)

      // Latitude wireframe rings
      const latitudes = [-0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75]
      latitudes.forEach((latY) => {
        const ringR = Math.sqrt(Math.max(0, 1 - latY * latY))
        const numSegments = 60
        ctx.beginPath()
        let first = true
        for (let s = 0; s <= numSegments; s++) {
          const a = (s / numSegments) * Math.PI * 2
          const lx = Math.cos(a) * ringR
          const ly = latY
          const lz = Math.sin(a) * ringR

          const x1 = lx * cosYaw - lz * sinYaw
          const z1 = lx * sinYaw + lz * cosYaw
          const y2 = ly * cosPitch - z1 * sinPitch
          const z2 = ly * sinPitch + z1 * cosPitch

          if (z2 > -0.15) {
            const screenX = cx + x1 * globeRadius
            const screenY = cy + y2 * globeRadius
            if (first) {
              ctx.moveTo(screenX, screenY)
              first = false
            } else {
              ctx.lineTo(screenX, screenY)
            }
          } else {
            first = true
          }
        }
        ctx.strokeStyle = latY === 0 ? 'rgba(213, 255, 50, 0.18)' : 'rgba(213, 255, 50, 0.08)'
        ctx.lineWidth = latY === 0 ? 1.2 : 0.9
        ctx.stroke()
      })

      // Longitude wireframe meridians (rotating)
      const meridians = [0, Math.PI / 4, Math.PI / 2, (3 * Math.PI) / 4]
      meridians.forEach((meridianAngle) => {
        const numSegments = 60
        ctx.beginPath()
        let first = true
        for (let s = 0; s <= numSegments; s++) {
          const a = (s / numSegments) * Math.PI * 2
          const lx = Math.cos(meridianAngle) * Math.sin(a)
          const ly = Math.cos(a)
          const lz = Math.sin(meridianAngle) * Math.sin(a)

          const x1 = lx * cosYaw - lz * sinYaw
          const z1 = lx * sinYaw + lz * cosYaw
          const y2 = ly * cosPitch - z1 * sinPitch
          const z2 = ly * sinPitch + z1 * cosPitch

          if (z2 > -0.12) {
            const screenX = cx + x1 * globeRadius
            const screenY = cy + y2 * globeRadius
            if (first) {
              ctx.moveTo(screenX, screenY)
              first = false
            } else {
              ctx.lineTo(screenX, screenY)
            }
          } else {
            first = true
          }
        }
        ctx.strokeStyle = 'rgba(213, 255, 50, 0.07)'
        ctx.lineWidth = 0.8
        ctx.stroke()
      })

      // Project all 3D surface points
      const projected = points.map((p) => {
        const x1 = p.x * cosYaw - p.z * sinYaw
        const z1 = p.x * sinYaw + p.z * cosYaw
        const y2 = p.y * cosPitch - z1 * sinPitch
        const z2 = p.y * sinPitch + z1 * cosPitch
        return {
          px: cx + x1 * globeRadius,
          py: cy + y2 * globeRadius,
          pz: z2,
          isHot: p.isHot,
        }
      })

      // Draw dithered points
      for (let i = 0; i < projected.length; i++) {
        const pt = projected[i]
        if (pt.pz > -0.05) {
          const depthAlpha = Math.max(0.12, (pt.pz + 0.1) / 1.1)
          if (pt.isHot) {
            // Pulse hotspot target
            const pulse = (Math.sin(frameCount * 0.12 + i) + 1) * 0.5
            ctx.fillStyle = `rgba(255, 71, 71, ${0.75 + pulse * 0.25})`
            ctx.fillRect(pt.px - 3, pt.py - 3, 6, 6)

            ctx.strokeStyle = `rgba(213, 255, 50, ${0.45 + pulse * 0.45})`
            ctx.lineWidth = 1.2
            ctx.strokeRect(pt.px - 6, pt.py - 6, 12, 12)
          } else {
            // Regular 1-bit dither particle
            ctx.fillStyle = `rgba(213, 255, 50, ${depthAlpha * 0.9})`
            const size = pt.pz > 0.4 ? 3.2 : 2.0
            ctx.fillRect(pt.px - size / 2, pt.py - size / 2, size, size)
          }
        }
      }

      ctx.restore()
      animationId = requestAnimationFrame(render)
    }

    render()

    return () => {
      cancelAnimationFrame(animationId)
      window.removeEventListener('resize', updateSize)
    }
  }, [autoRotate])

  const handlePointerDown = (e) => {
    isDraggingRef.current = true
    lastMouseRef.current = { x: e.clientX, y: e.clientY }
  }

  const handlePointerMove = (e) => {
    if (!isDraggingRef.current) return
    const dx = e.clientX - lastMouseRef.current.x
    const dy = e.clientY - lastMouseRef.current.y
    rotationRef.current.yaw += dx * 0.009
    rotationRef.current.pitch = Math.max(-1.3, Math.min(1.3, rotationRef.current.pitch + dy * 0.009))
    lastMouseRef.current = { x: e.clientX, y: e.clientY }
  }

  const handlePointerUp = () => {
    isDraggingRef.current = false
  }

  return (
    <div className={`relative flex flex-col items-center select-none ${className}`}>
      {/* Top telemetry badge */}
      <div className="mb-3 flex items-center gap-2.5 border border-line2 bg-panel2/95 px-4 py-1.5 font-mono text-[11px] text-fog shadow-sm">
        <span className="h-2 w-2 animate-ping bg-acid" />
        <span className="font-bold text-acid uppercase tracking-[0.22em]">ПЛАНЕТА</span>
        <span className="text-dim">//</span>
        <span className="text-slate-700 tracking-wider font-semibold">{activeSignal}</span>
      </div>

      {/* Much larger interactive canvas viewport */}
      <div
        className="group relative h-80 w-80 sm:h-[380px] sm:w-[380px] md:h-[440px] md:w-[440px] lg:h-[480px] lg:w-[480px] cursor-grab active:cursor-grabbing transition-transform hover:scale-[1.01]"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
        title="Зажмите и перетащите мышь для свободного 3D-вращения планеты"
      >
        <canvas ref={canvasRef} className="h-full w-full" />

        {/* High-tech Radar HUD corner brackets */}
        <span className="absolute left-1 top-1 h-5 w-5 border-l-2 border-t-2 border-acid/80" />
        <span className="absolute right-1 top-1 h-5 w-5 border-r-2 border-t-2 border-acid/80" />
        <span className="absolute bottom-1 left-1 h-5 w-5 border-b-2 border-l-2 border-acid/80" />
        <span className="absolute bottom-1 right-1 h-5 w-5 border-b-2 border-r-2 border-acid/80" />
      </div>
    </div>
  )
}
