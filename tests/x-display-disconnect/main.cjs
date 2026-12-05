const { app, BrowserWindow, ipcMain } = require("electron");
const path = require("node:path");

app.whenReady().then(async () => {
  const utils = require(process.env.DPE_TEST_UTILS);
  const window = new BrowserWindow({
    show: false,
    webPreferences: { sandbox: false, preload: path.join(__dirname, "preload.cjs") },
  });
  ipcMain.once("watching", () => {
    console.log("watchers ready");
    process.stdin.once("data", () => window.webContents.send("query-idle"));
  });
  ipcMain.once("idle", (_, rendererType) => {
    const mainType = typeof utils.getWaylandSystemIdleTimeMs();
    console.log("idle query returned", mainType, rendererType);
    app.quit();
  });
  await window.loadURL("data:text/html,disconnect");
});
