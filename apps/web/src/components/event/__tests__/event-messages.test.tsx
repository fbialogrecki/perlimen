import { expect, test } from "bun:test"
import { NextIntlClientProvider } from "next-intl"
import { AppRouterContext } from "next/dist/shared/lib/app-router-context.shared-runtime"
import { renderToStaticMarkup } from "react-dom/server"

import { testProvider } from "@/i18n/client-catalog.fixture"
import en from "../../../../messages/en.json"
import pl from "../../../../messages/pl.json"
import { DoorCheckIn, DoorStaffManager, ManagerGuestlist } from "../event-access-tools"
import { EventUpdateForm } from "../event-update-form"

const router = { bfcacheId: "test", push() {}, refresh() {}, replace() {}, back() {}, forward() {}, prefetch() {} }

test("only event tools need the access and update catalogs in each locale", () => {
  for (const messages of [en, pl]) {
    expect(testProvider(messages, "public").messages).not.toHaveProperty("eventDetail")
    expect(testProvider(messages, "app").messages).not.toHaveProperty("eventDetail")
    const html = renderToStaticMarkup(
      <AppRouterContext.Provider value={router}>
        <NextIntlClientProvider {...testProvider(messages, "eventAccess")}>
          <DoorCheckIn slug="night" />
          <ManagerGuestlist entries={[]} slug="night" />
          <DoorStaffManager assignments={[]} slug="night" />
        </NextIntlClientProvider>
        <NextIntlClientProvider {...testProvider(messages, "eventUpdates")}>
          <EventUpdateForm slug="night" />
        </NextIntlClientProvider>
      </AppRouterContext.Provider>,
    )
    expect(html).toContain(messages.eventDetail.access.checkIn)
    expect(html).toContain(messages.eventDetail.updates.publish)
  }
})
