import type { Metadata } from "next"
import { getTranslations } from "next-intl/server"
import { redirect } from "next/navigation"

import { FontPreload } from "@/app/fonts/preload"
import { auth } from "@/auth"
import { AuthCard } from "@/components/auth/auth-card"
import { AuthShell } from "@/components/auth/auth-shell"
import { ClientMessages } from "@/i18n/client-messages"
import { authenticatedHref } from "@/lib/auth/routing"
import { safeInternalHref } from "@/lib/safe-href"

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("authFlow.metadata")
  return { title: t("registerTitle"), description: t("registerDescription") }
}

export const dynamic = "force-dynamic"

export default async function RegisterPage({
  searchParams,
}: {
  searchParams: Promise<{ callbackUrl?: string }>
}) {
  const { callbackUrl } = await searchParams
  const safeCallback = safeInternalHref(callbackUrl, "/app") ?? "/app"
  const session = await auth()
  if (session?.user) redirect(authenticatedHref(session, safeCallback))

  return (
    <AuthShell>
      <FontPreload name="ibm-plex-mono-latin-600-normal" />
      <ClientMessages scope="login">
        <AuthCard initialMode="register" callbackUrl={safeCallback} />
      </ClientMessages>
    </AuthShell>
  )
}
