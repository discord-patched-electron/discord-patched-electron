const { ipcRenderer } = require("electron");
const utils = require(process.env.DPE_TEST_UTILS);

ipcRenderer.once("query-idle", () => {
  ipcRenderer.send("idle", typeof utils.getWaylandSystemIdleTimeMs());
});
ipcRenderer.send("watching");
