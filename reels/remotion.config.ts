/**
 * Note: When using the Node.JS APIs, the config file
 * doesn't apply. Instead, pass options directly to the APIs.
 *
 * All configuration options: https://remotion.dev/docs/config
 */

import { Config } from "@remotion/cli/config";

Config.setRspack(true);
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setDefaultPremountInSeconds(2);

// Remotion's downloaded headless Chrome crashes on this Mac ("icudtl.dat not found in bundle"),
// so render with the installed Google Chrome instead.
// Other machines use Remotion's own Chrome.
if (process.platform === "darwin") {
  Config.setBrowserExecutable("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
  Config.setChromeMode("chrome-for-testing");
}
