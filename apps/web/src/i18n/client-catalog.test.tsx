import { expect, test } from "bun:test"
import { NextIntlClientProvider } from "next-intl"
import { renderToStaticMarkup } from "react-dom/server"

import ErrorPage from "@/app/error"
import en from "../../messages/en.json"
import pl from "../../messages/pl.json"
import { testProvider } from "./client-catalog.fixture"

test("the root boundary renders a localized fallback without any page provider", () => {
  for (const messages of [en, pl]) {
    const html = renderToStaticMarkup(
      <NextIntlClientProvider {...testProvider(messages, "root")}>
        <ErrorPage error={new Error("private diagnostic")} retry={() => {}} />
      </NextIntlClientProvider>,
    )
    expect(html).toContain(messages.errorPages.errorTitle)
    expect(html).toContain(messages.errorPages.retry)
    expect(html).not.toContain("private diagnostic")
  }
})
