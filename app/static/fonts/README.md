# Fonts

Chess Arena uses **system font stacks** (Segoe UI, Noto Sans Arabic, Tahoma, Inter, Roboto…) defined in
`css/main.css`, so the app works fully offline with no font licensing issues.

To bundle a font (e.g. an OFL-licensed Arabic font such as *Noto Kufi Arabic*), place the `.woff2` files here,
add an `@font-face` rule at the top of `main.css`, and add its license to `THIRD_PARTY_LICENSES.md`.
