import type { Metadata, Viewport } from "next"
import { getLocale } from "next-intl/server"
import type { ReactNode } from "react"

import { ClientMessages } from "@/i18n/client-messages"
import { FontPreload } from "./fonts/preload"
import "./fonts/fonts.css"
import "./globals.css"

export const metadata: Metadata = {
  title: {
    default: "Perlimen",
    template: "%s — Perlimen",
  },
  description:
    "Chronological social platform for underground events, artists, clubs and collectives.",
}

export const viewport: Viewport = { themeColor: "#030303" }

export default async function RootLayout({ children }: { children: ReactNode }) {
  const locale = await getLocale()

  return (
    <html lang={locale} className="h-full">
      <body className="min-h-full bg-pitch font-sans text-raw-white">
        <FontPreload name="archivo-latin-wght-normal" />
        <FontPreload name="ibm-plex-mono-latin-400-normal" />
        {locale === "pl" && <FontPreload name="archivo-latin-ext-wght-normal" />}
        <ClientMessages scope="root">{children}</ClientMessages>
      </body>
    </html>
  )
}
