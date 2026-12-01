import { createApp } from "vue";
import App from "./App.vue";
import PageContainer from "./components/PageContainer.vue";
import StatusSummary from "./components/StatusSummary.vue";
import PanelCard from "./components/PanelCard.vue";
import PageHeader from "./components/PageHeader.vue";
import FormField from "./components/FormField.vue";
import LogViewer from "./components/LogViewer.vue";
import "./style.css";

const navRoot = document.getElementById("workspace-nav-root");
if (navRoot) {
  createApp(App).mount(navRoot);
}

const statusRoot = document.getElementById("status-summary-root");
if (statusRoot) {
  createApp(StatusSummary).mount(statusRoot);
}

const pageRoot = document.getElementById("page-container-root");
if (pageRoot) {
  const pageNodes = [
    document.getElementById("guide"),
    document.querySelector(".workspace-nav"),
    document.querySelector(".grid"),
  ].filter(Boolean);
  pageNodes.forEach((element) => element.remove());
  createApp(PageContainer, { elements: pageNodes }).mount(pageRoot);
}

function preserveWithComponent(selector, component) {
  for (const element of [...document.querySelectorAll(selector)]) {
    const mountPoint = document.createElement("span");
    element.parentNode.insertBefore(mountPoint, element);
    element.remove();
    createApp(component, { element }).mount(mountPoint);
  }
}

preserveWithComponent(".panel", PanelCard);
preserveWithComponent(".workspace-label", PageHeader);
preserveWithComponent(".ov-field", FormField);
preserveWithComponent("#log-box", LogViewer);
