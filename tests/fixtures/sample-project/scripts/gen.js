const fs = require("fs");
const path = require("path");

const root = path.join(__dirname, "..");
const ops = fs
  .readFileSync(path.join(root, "schema.yaml"), "utf8")
  .split("\n")
  .map((line) => line.match(/^\s*-\s*(\w+)\s*$/))
  .filter(Boolean)
  .map((m) => m[1]);

const body = ops
  .map((op) => `export const ${op} = (id: string) => fetch(\`/api/${op}/\${id}\`);`)
  .join("\n");
fs.writeFileSync(
  path.join(root, "src/gen/client.ts"),
  `// GENERATED FILE, do not edit by hand.\n// Generated from schema.yaml by \`make gen\`.\n${body}\n`
);
console.log(`generated ${ops.length} operations`);
