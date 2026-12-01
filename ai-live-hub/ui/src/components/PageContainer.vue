<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import WorkspaceNavigation from "./WorkspaceNavigation.vue";
import WorkspacePage from "./WorkspacePage.vue";
import { WORKSPACES } from "../workspaces.js";

defineProps({
  sections: { type: Object, required: true },
});

const workspaceIds = new Set(WORKSPACES.map(({ id }) => id));
const activeWorkspace = ref(readWorkspaceFromUrl());

function readWorkspaceFromUrl() {
  const requested = new URL(window.location.href).searchParams.get("workspace");
  return workspaceIds.has(requested) ? requested : "overview";
}

function syncWorkspaceUrl(replace = false) {
  const url = new URL(window.location.href);
  url.searchParams.set("workspace", activeWorkspace.value);
  window.history[replace ? "replaceState" : "pushState"]({}, "", url);
}

function navigateToWorkspace(id) {
  if (!workspaceIds.has(id) || id === activeWorkspace.value) {
    return;
  }
  activeWorkspace.value = id;
  syncWorkspaceUrl();
}

function onPopState() {
  activeWorkspace.value = readWorkspaceFromUrl();
}

onMounted(() => {
  if (new URL(window.location.href).searchParams.get("workspace") !== activeWorkspace.value) {
    syncWorkspaceUrl(true);
  }
  window.addEventListener("popstate", onPopState);
});

onUnmounted(() => window.removeEventListener("popstate", onPopState));
</script>

<template>
  <div class="ui-workspace-shell">
    <WorkspaceNavigation
      :active-id="activeWorkspace"
      @navigate="navigateToWorkspace"
    />
    <main class="ui-workspace-main">
      <WorkspacePage
        v-for="workspace in WORKSPACES"
        :key="workspace.id"
        :workspace="workspace"
        :elements="sections[workspace.id]"
        :active="workspace.id === activeWorkspace"
        @navigate="navigateToWorkspace"
      />
    </main>
  </div>
</template>
