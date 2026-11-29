import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import { homedir } from "node:os";
import { resolve } from "node:path";

const desktop = resolve(import.meta.dirname, "..");
const root = resolve(desktop, "..");
const separator = process.platform === "win32" ? ";" : ":";
const triple = execFileSync("rustc", ["--print", "host-tuple"], {
  encoding: "utf8",
}).trim();
const extension = process.platform === "win32" ? ".exe" : "";
const output = resolve(desktop, "src-tauri", "binaries");

const npm = process.platform === "win32" ? "npm.cmd" : "npm";
execFileSync(npm, ["run", "build"], {
  cwd: resolve(root, "web"),
  stdio: "inherit",
  shell: process.platform === "win32",
});

const pyInstallerArgs = [
  "run",
  "pyinstaller",
  "--noconfirm",
  "--clean",
  "--onefile",
  "--name",
  "orin-runtime",
  "--paths",
  root,
  "--add-data",
  `${resolve(root, "web", "out")}${separator}web/out`,
  "--add-data",
  `${resolve(root, "evaluation", "fixtures")}${separator}evaluation/fixtures`,
  "--add-data",
  `${resolve(root, "orchestration", "interfaces", "setup.html")}${separator}orchestration/interfaces`,
  "--collect-data",
  "tzdata",
  "--distpath",
  resolve(desktop, "build", "sidecar"),
  "--workpath",
  resolve(desktop, "build", "pyinstaller"),
  "--specpath",
  resolve(desktop, "build"),
  resolve(desktop, "sidecar.py"),
];

// The shared preview client is injected at build time and never committed.
// Users can still override it with ORIN_GOOGLE_CLIENT_FILE at runtime.
const clientSource = process.env.ORIN_GOOGLE_CLIENT_FILE
  ? resolve(process.env.ORIN_GOOGLE_CLIENT_FILE)
  : resolve(homedir(), ".orion", "config", "google_oauth_client.json");
if (existsSync(clientSource)) {
  const buildDir = resolve(desktop, "build");
  mkdirSync(buildDir, { recursive: true });
  const bundledClient = resolve(buildDir, "google_oauth_client.json");
  copyFileSync(clientSource, bundledClient);
  pyInstallerArgs.push("--add-data", `${bundledClient}${separator}.`);
  console.log("Bundling the shared Google OAuth client");
} else {
  console.warn(
    "No Google OAuth client bundled. Set ORIN_GOOGLE_CLIENT_FILE or place " +
      "google_oauth_client.json in ~/.orion/config before building.",
  );
}

execFileSync("uv", pyInstallerArgs, { cwd: root, stdio: "inherit" });

mkdirSync(output, { recursive: true });
copyFileSync(
  resolve(desktop, "build", "sidecar", `orin-runtime${extension}`),
  resolve(output, `orin-runtime-${triple}${extension}`),
);
