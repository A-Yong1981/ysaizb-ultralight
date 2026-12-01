import { createApp } from "vue";
import App from "./App.vue";
import StatusSummary from "./components/StatusSummary.vue";
import PanelCard from "./components/PanelCard.vue";
import FormField from "./components/FormField.vue";
import LogViewer from "./components/LogViewer.vue";
import "./style.css";

const statusRoot = document.getElementById("status-summary-root");
if (statusRoot) {
  createApp(StatusSummary).mount(statusRoot);
}

const workspaceSelectors = {
  overview: ["#guide"],
  hosts: ["#host-management", "#tts-settings"],
  live: ["#narration-panel", "#topic-panel", "#activity-panel"],
  platform: [
    "#preview-panel",
    "#platform-panel",
    "#obs-settings",
    "#background-settings",
    "#adv-overlay",
  ],
  library: ["#script-panel", "#article-converter"],
  settings: ["#adv-guide", "#automation-panel"],
};

const sections = Object.fromEntries(
  Object.entries(workspaceSelectors).map(([id, selectors]) => {
    const elements = selectors.map((selector) => document.querySelector(selector));
    const missing = selectors.filter((_, index) => !elements[index]);
    if (missing.length) {
      throw new Error(`工作区 ${id} 缺少页面模块: ${missing.join(", ")}`);
    }
    return [id, elements];
  }),
);

const pageRoot = document.getElementById("page-container-root");
if (!pageRoot) {
  throw new Error("缺少 Vue 工作区挂载点 #page-container-root");
}
createApp(App, { sections }).mount(pageRoot);
document.querySelector(".grid")?.remove();

function preserveWithComponent(selector, component) {
  for (const element of [...document.querySelectorAll(selector)]) {
    const mountPoint = document.createElement("span");
    element.parentNode.insertBefore(mountPoint, element);
    element.remove();
    createApp(component, { element }).mount(mountPoint);
  }
}

preserveWithComponent(".panel", PanelCard);
preserveWithComponent(".ov-field", FormField);
preserveWithComponent("#log-box", LogViewer);
