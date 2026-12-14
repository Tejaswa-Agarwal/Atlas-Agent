# Third-party notices

## Instrument Sans

Copyright 2022 The Instrument Sans Project Authors. Distributed locally via @fontsource/instrument-sans under the [SIL Open Font License 1.1](frontend/Instrument-Sans-LICENSE.txt).

## ClawUI and OpenClaw

Atlas adapts ClawUI revision `af3b080d659c6c90300d5141b1bbcb3f4a42d338`. ClawUI declares MIT in its README and identifies OpenClaw as its upstream. The distribution includes the upstream MIT text and OpenClaw Foundation copyright notice. [ClawUI source and licence declaration](https://github.com/imphillip/clawui/tree/af3b080d659c6c90300d5141b1bbcb3f4a42d338) · [OpenClaw licence](https://github.com/openclaw/openclaw/blob/main/LICENSE)

| Atlas location | Material adapted |
| --- | --- |
| `frontend/src/clawui/shell.ts` | Lit shell, navigation item and appearance toggle templates from `src/ui/app-render.ts` and `src/ui/app-render.helpers.ts` |
| `frontend/src/clawui/icons.ts` and `theme.ts` | SVG icon templates and palette/appearance resolution from `src/ui/icons.ts` and `src/ui/theme.ts` |
| `frontend/src/clawui/*.css` | Base tokens, shell and responsive layout, login gate, chat layout and grouped message styles |
| `frontend/src/shell.tsx`, `access.tsx` and `chat.tsx` | Atlas integration of the shell, sign-in and conversation presentation |

The complete [notice](frontend/public/licenses/clawui.txt) is copied to the Vite distribution and available from Account Settings or `/dashboard/next/licenses/clawui.txt`. Atlas also uses Lucide through `lucide-react` under its upstream licence.
