import { readFileSync } from "node:fs";

// Use the installed formatters directly. A learner's file is input data, and
// formatting never loads or executes the file or any project configuration.
const language = process.argv[2];
const source = readFileSync(0, "utf8");

try {
  let result;
  if (language === "python") {
    const { Workspace, PositionEncoding } = await import("@astral-sh/ruff-wasm-nodejs");
    const workspace = new Workspace({}, PositionEncoding.Utf16);
    result = workspace.format(source);
  } else {
    const { format } = await import("prettier");
    const options = {
      javascript: { parser: "babel" },
      typescript: { parser: "typescript" },
      java: { parser: "java", tabWidth: 4, plugins: ["prettier-plugin-java"] },
    };
    result = await format(source, options[language]);
  }
  process.stdout.write(result);
} catch (error) {
  const missing = ["ERR_MODULE_NOT_FOUND", "MODULE_NOT_FOUND", "ENOENT"].includes(error.code);
  process.stderr.write(missing ? "Install the local formatters with npm ci in the repo root." : String(error.message || error));
  process.exitCode = missing ? 2 : 1;
}
