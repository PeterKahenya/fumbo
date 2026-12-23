// @vitest-environment node
import { resolve } from "node:path";
import { ESLint } from "eslint";
import { expect, it } from "vitest";

it("raw HTML is refused by the linter", async () => {
  const eslint = new ESLint({ cwd: resolve(__dirname, "..") });
  const [result] = await eslint.lintText(
    'export const Raw = () => <p dangerouslySetInnerHTML={{ __html: "x" }} />;\n',
    { filePath: "components/Raw.tsx" },
  );
  expect(result?.messages.map((message) => message.ruleId)).toContain("react/no-danger");
}, 30_000);
