import { getSession, type Session } from "@/lib/auth/session"

/** Product session resolved from the opaque HttpOnly cookie by the users API. */
export type PerlimenSession = Session

export async function auth(): Promise<PerlimenSession | null> {
  return getSession()
}
