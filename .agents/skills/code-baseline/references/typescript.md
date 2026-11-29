# TypeScript and JavaScript

## Package manager

- Bun everywhere: `bun install`, `bun run <script>`, and a committed `bun.lock`.
- Do not commit `package-lock.json`, `yarn.lock`, or `pnpm-lock.yaml`.
- CI installs with `bun install --frozen-lockfile`.
- Use `npx` only for one-off tools that are not project dependencies (for example `markdownlint-cli2`),
  pinned to an exact version.

## Compiler

- New code is TypeScript; plain JavaScript only for config files that must be (`eslint.config.mjs`).
- `tsconfig.json` sets `"strict": true`, `"target": "ES2022"`, and `NodeNext` (or `Node16`) module resolution.
- Do not weaken `strict` or add `// @ts-ignore`;
  use `// @ts-expect-error` with a reason when there is no alternative.

## Lint and format

- ESLint with a flat config (`eslint.config.mjs`) and `typescript-eslint`.
- Prettier for formatting, with defaults apart from what `.editorconfig` already sets.
- Lint and format are separate: no stylistic ESLint rules that fight Prettier.

## Scripts

Every `package.json` exposes the same names, so the command is predictable across repos:

| Script | Does |
| ------ | ---- |
| `lint` | ESLint |
| `format` | Prettier check (`format:fix` writes) |
| `typecheck` | `tsc --noEmit` |
| `test` | The test runner |
| `build` | Compile or bundle, where the project ships output |

## Tests

Use the runner the project type calls for:
Playwright for browser tests, Mocha under `@vscode/test-electron` for VS Code extensions,
and `bun test` for plain libraries.
