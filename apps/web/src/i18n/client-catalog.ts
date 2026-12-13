import type { Messages } from "next-intl"

export type AuthScope = "login" | "utility" | "onboarding"
export type ClientScope = AuthScope | "root" | "public" | "app" |
  "settings" | "notifications" | "organizerPages" | "eventEditor" | "eventAccess" | "eventUpdates"

// Nested next-intl providers replace their parent's messages. Keep each
// self-contained form small and include the shared controls in both shells.
export function clientCatalog(m: Messages, scope: ClientScope) {
  switch (scope) {
    case "login": return { authFlow: m.authFlow }
    case "utility": return { authFlow: m.authFlow, authUtility: m.authUtility }
    case "onboarding": return { onboarding: m.onboarding }
    case "settings": return { common: m.common, settings: m.settings }
    case "notifications": return { notifications: m.notifications }
    case "organizerPages": return { organizerPages: m.organizerPages }
    case "eventEditor": return { eventEditor: m.eventEditor }
    case "eventAccess": return { eventDetail: { access: m.eventDetail.access } }
    case "eventUpdates": return { eventDetail: { updates: m.eventDetail.updates } }
  }

  const root = {
    common: m.common,
    auth: m.auth,
    authFlow: { redirecting: m.authFlow.redirecting },
    authServiceUnavailable: m.authServiceUnavailable,
    errorPages: m.errorPages,
  }
  if (scope === "root") return root
  const details = {
    ...root,
    commentComposer: m.commentComposer,
    eventCard: m.eventCard,
    post: m.post,
    profileActions: m.profileActions,
    safety: m.safety,
  }
  if (scope === "public") return details
  return {
    ...details,
    actions: m.actions,
    authUtility: { banner: m.authUtility.banner },
    composer: m.composer,
    groupDetail: { membership: m.groupDetail.membership },
    navigation: m.navigation,
    searchPage: { filters: m.searchPage.filters },
    shell: m.shell,
  }
}
