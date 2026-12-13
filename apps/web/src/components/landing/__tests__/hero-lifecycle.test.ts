import { describe, expect, test } from "bun:test"

import { startHeroVisual, type HeroFactory, type HeroScene } from "../hero-lifecycle"

class Target {
  listeners = new Map<string, Set<() => void>>()
  addEventListener(type: string, listener: () => void) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set())
    this.listeners.get(type)!.add(listener)
  }
  removeEventListener(type: string, listener: () => void) {
    this.listeners.get(type)?.delete(listener)
  }
  emit(type: string) {
    for (const listener of this.listeners.get(type) ?? []) listener()
  }
  count() {
    return [...this.listeners.values()].reduce((sum, set) => sum + set.size, 0)
  }
}

function setup({ reduced = false, hidden = false } = {}) {
  const media = Object.assign(new Target(), { matches: reduced })
  const doc = Object.assign(new Target(), { hidden })
  let report: (onscreen: boolean) => void = () => {}
  let observing = false
  const env = {
    matchMedia: () => media,
    document: doc,
    observe(onChange: (onscreen: boolean) => void) {
      report = onChange
      observing = true
      return () => {
        observing = false
      }
    },
  }
  const calls: string[] = []
  const scene: HeroScene = {
    setRunning: (running) => calls.push(running ? "run" : "pause"),
    dispose: () => calls.push("dispose"),
  }
  const live: boolean[] = []
  let loads = 0
  let mounts = 0
  let fail = () => {}
  let resolve: (factory: HeroFactory) => void = () => {}
  let reject = () => {}
  const load = () => {
    loads++
    return new Promise<HeroFactory>((done, error) => {
      resolve = done
      reject = error
    })
  }
  const stop = startHeroVisual(env, load, (value) => live.push(value))
  return {
    media,
    doc,
    calls,
    live,
    stop,
    scene,
    loads: () => loads,
    mounts: () => mounts,
    onscreen: (value: boolean) => report(value),
    observing: () => observing,
    fail: () => fail(),
    reject: async () => {
      reject()
      await Promise.resolve()
    },
    resolve: async (factory: HeroFactory = () => scene) => {
      resolve((onLost) => {
        mounts++
        fail = onLost
        return factory(onLost)
      })
      await Promise.resolve()
    },
  }
}

describe("startHeroVisual", () => {
  test("reduced motion never requests the scene chunk", () => {
    const hero = setup({ reduced: true })
    expect(hero.loads()).toBe(0)
    expect(hero.observing()).toBe(false)
  })

  test("runs only while loaded, visible, on screen and motion allowed", async () => {
    const hero = setup()
    hero.onscreen(true)
    expect(hero.calls).toEqual([])

    await hero.resolve()
    expect(hero.live).toEqual([true])
    expect(hero.calls).toEqual(["run"])

    hero.doc.hidden = true
    hero.doc.emit("visibilitychange")
    hero.doc.hidden = false
    hero.doc.emit("visibilitychange")
    hero.onscreen(false)
    hero.onscreen(true)
    hero.media.matches = true
    hero.media.emit("change")
    expect(hero.loads()).toBe(1)
    expect(hero.calls).toEqual(["run", "pause", "run", "pause", "run", "pause"])
    expect(hero.live.at(-1)).toBe(false)
  })

  test("defers the download until visible and on screen, even during tab changes", async () => {
    const hero = setup({ hidden: true })
    hero.onscreen(true)
    expect(hero.loads()).toBe(0)
    hero.onscreen(false)
    hero.doc.hidden = false
    hero.doc.emit("visibilitychange")
    expect(hero.loads()).toBe(0)
    hero.onscreen(true)
    expect(hero.loads()).toBe(1)
    await hero.resolve()
    expect(hero.calls).toEqual(["run"])
  })

  for (const reason of ["offscreen", "hidden", "reduced motion"] as const) {
    test(`defers mount when ${reason} interrupts the import and resumes once`, async () => {
      const hero = setup()
      const interrupt = (value: boolean) => {
        if (reason === "offscreen") hero.onscreen(!value)
        if (reason === "hidden") {
          hero.doc.hidden = value
          hero.doc.emit("visibilitychange")
        }
        if (reason === "reduced motion") {
          hero.media.matches = value
          hero.media.emit("change")
        }
      }
      hero.onscreen(true)
      interrupt(true)
      await hero.resolve()
      expect(hero.mounts()).toBe(0)
      expect(hero.live).toEqual([])
      interrupt(false)
      interrupt(false)
      expect(hero.loads()).toBe(1)
      expect(hero.mounts()).toBe(1)
      expect(hero.live).toEqual([true])
      expect(hero.calls).toEqual(["run"])
    })
  }

  test("unsupported WebGL keeps the fallback", async () => {
    const hero = setup()
    hero.onscreen(true)
    await hero.resolve(() => null)
    hero.onscreen(false)
    hero.onscreen(true)
    expect(hero.mounts()).toBe(1)
    expect(hero.live).toEqual([])
    expect(hero.calls).toEqual([])
  })

  test("context loss disposes the scene and returns to the fallback", async () => {
    const hero = setup()
    hero.onscreen(true)
    await hero.resolve()
    hero.fail()
    expect(hero.calls).toEqual(["run", "dispose"])
    expect(hero.live).toEqual([true, false])

    hero.onscreen(false)
    hero.onscreen(true)
    expect(hero.calls).toEqual(["run", "dispose"])
  })

  test("a failed import never activates a later mount", async () => {
    const hero = setup()
    hero.onscreen(true)
    await hero.reject()
    hero.onscreen(false)
    hero.onscreen(true)
    expect(hero.loads()).toBe(1)
    expect(hero.mounts()).toBe(0)
    expect(hero.live).not.toContain(true)
  })

  test("context loss during mount disposes the new scene without showing it", async () => {
    const hero = setup()
    hero.onscreen(true)
    await hero.resolve((fail) => {
      fail()
      return hero.scene
    })
    expect(hero.calls).toEqual(["dispose"])
    expect(hero.live).toEqual([false])
  })

  test("unmount cancels pending and deferred mounts", async () => {
    for (const pending of [true, false]) {
      const hero = setup()
      hero.onscreen(true)
      hero.onscreen(false)
      if (!pending) await hero.resolve()
      hero.stop()
      if (pending) await hero.resolve()
      hero.onscreen(true)
      expect(hero.mounts()).toBe(0)
      expect(hero.live).toEqual([])
    }
  })

  test("unmount removes every listener and disposes once", async () => {
    const hero = setup()
    hero.onscreen(true)
    await hero.resolve()
    hero.stop()
    hero.fail()
    expect(hero.calls).toEqual(["run", "dispose"])
    expect(hero.doc.count() + hero.media.count()).toBe(0)
    expect(hero.observing()).toBe(false)
  })
})
