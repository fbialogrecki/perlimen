export interface HeroScene {
  setRunning(running: boolean): void
  dispose(): void
}

export type HeroFactory = (onLost: () => void) => HeroScene | null

interface Listenable {
  addEventListener(type: string, listener: () => void): void
  removeEventListener(type: string, listener: () => void): void
}

export interface HeroEnv {
  matchMedia(query: string): Listenable & { matches: boolean }
  document: Listenable & { hidden: boolean }
  /** Reports whether the hero is on screen; returns its own teardown. */
  observe(onChange: (onscreen: boolean) => void): () => void
}

export const REDUCED_MOTION = "(prefers-reduced-motion: reduce)"

/**
 * Load the chunk once, then recheck visibility and motion before creating
 * WebGL resources. Mounting draws the first frame synchronously. A failed
 * import, unsupported WebGL or context loss leaves the CSS fallback visible.
 */
export function startHeroVisual(
  env: HeroEnv,
  load: () => Promise<HeroFactory>,
  onLive: (live: boolean) => void,
): () => void {
  const reduced = env.matchMedia(REDUCED_MOTION)
  if (reduced.matches) return () => {}

  let requested = false
  let mount: HeroFactory | null = null
  let scene: HeroScene | null = null
  let stopped = false
  let running = false
  let onscreen = false

  const teardown = () => {
    stopped = true
    mount = null
    scene?.dispose()
    scene = null
  }
  const fail = () => {
    if (stopped) return
    teardown()
    onLive(false)
  }
  const sync = () => {
    if (stopped) return
    const active = !env.document.hidden && onscreen && !reduced.matches
    if (active && !requested) {
      requested = true
      load().then((factory) => {
        if (stopped) return
        mount = factory
        sync()
      }, fail)
      return
    }
    if (active && mount) {
      const create = mount
      mount = null
      let created: HeroScene | null
      try {
        created = create(fail)
      } catch {
        fail()
        return
      }
      if (!created) return
      if (stopped) {
        created.dispose()
        return
      }
      scene = created
    }
    if (!scene || active === running) return
    running = active
    scene.setRunning(active)
    onLive(active)
  }

  env.document.addEventListener("visibilitychange", sync)
  reduced.addEventListener("change", sync)
  const unobserve = env.observe((next) => {
    onscreen = next
    sync()
  })

  return () => {
    teardown()
    env.document.removeEventListener("visibilitychange", sync)
    reduced.removeEventListener("change", sync)
    unobserve()
  }
}
