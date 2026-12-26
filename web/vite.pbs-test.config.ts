// Production build configuration for isolated PBS tests; it never packages or touches shared dist.
import { readdirSync, realpathSync } from "node:fs";
import { isAbsolute, relative, resolve, sep } from "node:path";
import { env } from "node:process";
import { fileURLToPath } from "node:url";

import { defineConfig, type Plugin, type PluginOption } from "vite";

import productionConfig from "./vite.config";

const PACKAGING_PLUGIN = "package-python-web-distribution";

function isInside(parent: string, child: string): boolean {
  const path = relative(parent, child);
  return path === "" || (!isAbsolute(path) && path !== ".." && !path.startsWith(`..${sep}`));
}

function requireIsolatedOutDir(): string {
  const requested = env.PBS_TEST_OUT_DIR;
  if (!requested || !isAbsolute(requested)) {
    throw new Error("PBS_TEST_OUT_DIR must be an explicit absolute isolated directory");
  }
  const directory = realpathSync.native(requested);
  for (const shared of ["./", "../src/"]) {
    const root = realpathSync.native(fileURLToPath(new URL(shared, import.meta.url)));
    if (isInside(root, directory)) {
      throw new Error("PBS_TEST_OUT_DIR must be outside the web and src trees");
    }
  }
  if (readdirSync(directory).length !== 0) {
    throw new Error("PBS_TEST_OUT_DIR must be empty");
  }
  return directory;
}

function hasName(plugin: PluginOption, name: string): boolean {
  return !!plugin && typeof plugin === "object" && "name" in plugin && plugin.name === name;
}

const outDir = requireIsolatedOutDir();
const productionPlugins = productionConfig.plugins ?? [];
for (const name of [PACKAGING_PLUGIN, "vite:vue", "monitor-contract-v2"]) {
  if (productionPlugins.filter((plugin) => hasName(plugin, name)).length !== 1) {
    throw new Error(`Expected exactly one production plugin named ${name}`);
  }
}

function guardOutput(): Plugin {
  return {
    name: "pbs-isolated-output-guard",
    enforce: "post",
    configResolved(config) {
      if (resolve(config.root, config.build.outDir) !== outDir || config.build.emptyOutDir !== false) {
        throw new Error("PBS build output must remain the explicit isolated directory");
      }
    },
  };
}

export default defineConfig({
  ...productionConfig,
  // The output directory starts empty, so no env file can load even without envFile: false.
  envDir: outDir,
  plugins: [
    ...productionPlugins.filter((plugin) => !hasName(plugin, PACKAGING_PLUGIN)),
    guardOutput(),
  ],
  build: { ...productionConfig.build, outDir, emptyOutDir: false },
});
