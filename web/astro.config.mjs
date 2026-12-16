// @ts-check
import { defineConfig } from "astro/config";

export default defineConfig({
  site: process.env["SITE_URL"] ?? "https://feed.kurianbenoy.org",
  output: "static",
  trailingSlash: "always",
  build: {
    format: "directory",
    // Every stylesheet is a file, so the Content-Security-Policy can forbid inline styles.
    inlineStylesheets: "never",
    assets: "_astro",
  },
  prefetch: false,
  devToolbar: { enabled: false },
});
