import { execSync } from "node:child_process";
import path from "node:path";

export default function build() {
  execSync("npx next build", { cwd: path.resolve(__dirname, ".."), stdio: "pipe" });
}
