# Self-hosted fonts

The production Content-Security-Policy only allows `font-src 'self'`, so these
font files are served from the application bundle. They were downloaded from
Google Fonts and are licensed under the SIL Open Font License 1.1.

| Family | Weights | Files | License |
| --- | --- | --- | --- |
| VT323 | 400 | `vt323-*` | `OFL-VT323.txt` |
| JetBrains Mono | 400–700 (variable) | `jetbrains-mono-*` | `OFL-JetBrainsMono.txt` |
| Source Serif 4 | 400–600 (variable), 400 italic | `source-serif-4-*` | `OFL-SourceSerif4.txt` |

Only the `latin` and `latin-ext` subsets are included. The `latin-ext` subset
keeps Turkish and other extended Latin characters in the intended typeface.

To refresh the files, request the Google Fonts CSS 2 API with a modern browser
User-Agent, keep the `latin` and `latin-ext` `@font-face` blocks, and download
the referenced WOFF2 files. The `@font-face` declarations live in
`src/index.css`.
