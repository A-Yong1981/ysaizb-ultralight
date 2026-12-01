<script setup>
import NavItem from "./NavItem.vue";
import { WORKSPACES } from "../workspaces.js";

defineProps({
  activeId: { type: String, required: true },
});

defineEmits(["navigate"]);
</script>

<template>
  <nav class="ui-workspace-nav" aria-label="工作区导航">
    <div class="ui-nav-title">工作区</div>
    <NavItem
      v-for="workspace in WORKSPACES"
      :key="workspace.id"
      :id="workspace.id"
      :label="workspace.label"
      :icon="workspace.icon"
      :active="activeId === workspace.id"
      @navigate="$emit('navigate', $event)"
    />
    <div class="ui-nav-footer">切换工作区不会中断当前直播。</div>
  </nav>
</template>
