type Font =
  | "archivo-latin-wght-normal"
  | "archivo-latin-ext-wght-normal"
  | `ibm-plex-mono-latin-${400 | 500 | 600}-normal`

// Match the CSS URL and CORS mode so the browser uses the same download.
export function FontPreload({ name }: { name: Font }) {
  return (
    <link
      rel="preload"
      as="font"
      type="font/woff2"
      crossOrigin="anonymous"
      href={`/fonts/v1/${name}.woff2`}
    />
  )
}
