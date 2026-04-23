/// <reference types="vite/client" />

interface ImportMetaEnv {
  /**
   * Base URL for the PoliSync backend API.
   * Defaults to "/api" (relative, served via the Vite dev proxy).
   * For production builds set VITE_API_BASE to an absolute URL, e.g.
   * `https://grc.example.com/api`.
   */
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
