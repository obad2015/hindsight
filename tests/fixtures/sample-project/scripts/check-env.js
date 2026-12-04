const fs = require("fs");

const env = Object.fromEntries(
  fs
    .readFileSync(".env", "utf8")
    .split("\n")
    .filter((line) => line.includes("="))
    .map((line) => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)])
);
if (!env.DATABASE_URL || !env.DATABASE_URL.includes("localhost")) {
  console.error(`Invalid DATABASE_URL for local dev: ${env.DATABASE_URL}`);
  process.exit(1);
}
console.log("env ok");
