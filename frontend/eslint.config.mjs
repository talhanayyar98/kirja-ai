// ESLint configuration: Next.js core-web-vitals + TypeScript rules, with Prettier owning
// formatting. ESLint stays on v9 because eslint-config-next 16.4.6 bundles plugins
// (react, jsx-a11y, import) whose peer dependencies stop at ESLint 9.
import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // Spec rule: no `any`. Already an error in the TypeScript preset; stated here so the
      // requirement is visible and survives preset changes.
      "@typescript-eslint/no-explicit-any": "error",
    },
  },
  // Last, so it switches off any stylistic rule that would fight Prettier.
  prettier,
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts"]),
]);

export default eslintConfig;
