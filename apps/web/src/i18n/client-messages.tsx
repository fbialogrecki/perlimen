import { NextIntlClientProvider } from "next-intl"
import { getMessages } from "next-intl/server"
import type { ReactNode } from "react"

import { clientCatalog, type ClientScope } from "./client-catalog"

export async function ClientMessages({ children, scope }: { children: ReactNode; scope: ClientScope }) {
  const messages = clientCatalog(await getMessages(), scope)
  return <NextIntlClientProvider messages={messages}>{children}</NextIntlClientProvider>
}
