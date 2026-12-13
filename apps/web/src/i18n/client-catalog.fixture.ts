import type { Messages } from "next-intl"

import pl from "../../messages/pl.json"
import { clientCatalog, type ClientScope } from "./client-catalog"

// Exercise the same projection as the server and fail on missing ICU keys.
export function testProvider(messages: Messages, scope: ClientScope) {
  return {
    locale: messages === pl ? "pl" : "en",
    timeZone: "UTC",
    messages: clientCatalog(messages, scope),
    onError(error: Error) { throw error },
  } as const
}
