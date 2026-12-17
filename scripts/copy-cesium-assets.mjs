import { cpSync, existsSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = resolve(root, "node_modules/cesium/Build/Cesium");
const destination = resolve(root, "public/cesium");

if (!existsSync(source)) {
  throw new Error("Cesium Build/Cesium assets were not found. Install the cesium package before preparing the viewer.");
}

mkdirSync(destination, { recursive: true });
cpSync(source, destination, { recursive: true, force: true });
