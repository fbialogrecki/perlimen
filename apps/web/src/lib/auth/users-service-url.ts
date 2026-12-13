export class UsersServiceConfigurationError extends Error {
  constructor(message = "USERS_SERVICE_URL is not configured") {
    super(message)
    this.name = "UsersServiceConfigurationError"
  }
}

export function resolveUsersServiceUrl(value: string | undefined, apiPort?: string): string {
  if (!value?.trim()) {
    throw new UsersServiceConfigurationError()
  }
  const base = value.replace(/\/$/, "")
  if (apiPort !== undefined) {
    const port = Number(apiPort)
    if (
      !Number.isInteger(port) || port < 1024 || port > 65535 ||
      String(port) !== apiPort || base !== `http://127.0.0.1:${port}/users`
    ) {
      throw new UsersServiceConfigurationError("Users service must use its configured loopback endpoint")
    }
  }
  return base
}
