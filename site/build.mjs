import { cpSync, mkdirSync, rmSync } from "node:fs";
import { join } from "node:path";

const root = process.cwd();
const out = join(root, "dist");
rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
for (const name of ["index.html", "features.html", "terminal.html", "install.html", "docs.html", "releases.html", "style.css"]) {
  cpSync(join(root, name), join(out, name));
}
console.log("site built: dist");
