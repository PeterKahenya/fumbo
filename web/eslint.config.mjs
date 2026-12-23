import coreWebVitals from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  {
    ignores: [
      ".next/**",
      "coverage/**",
      "playwright-report/**",
      "test-results/**",
      "next-env.d.ts",
    ],
  },
  ...coreWebVitals,
  ...typescript,
  {
    files: ["**/*.{jsx,tsx}"],
    // Text from sources and from the language model is untrusted.
    rules: { "react/no-danger": "error" },
  },
];

export default config;
