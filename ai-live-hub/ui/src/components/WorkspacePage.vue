<script setup>
import { onMounted, ref } from "vue";
import PageHeader from "./PageHeader.vue";

const props = defineProps({
  workspace: { type: Object, required: true },
  elements: { type: Array, required: true },
  active: { type: Boolean, default: false },
});

const emit = defineEmits(["navigate"]);
const content = ref(null);

const shortcuts = [
  { id: "live", icon: "▣", title: "进入直播控制", description: "讲稿、点播与直播记录" },
  { id: "hosts", icon: "◉", title: "管理主播形象", description: "主播切换、训练与声音设置" },
  { id: "platform", icon: "▤", title: "连接 OBS 与平台", description: "直播画面预览及平台接入" },
];

onMounted(() => {
  for (const element of props.elements) {
    content.value.appendChild(element);
  }
});
</script>

<template>
  <section
    class="ui-workspace-page"
    :aria-hidden="active ? 'false' : 'true'"
    v-show="active"
  >
    <PageHeader :title="workspace.title" :description="workspace.description" />
    <div v-if="workspace.id === 'overview'" class="workspace-shortcuts">
      <button
        v-for="shortcut in shortcuts"
        :key="shortcut.id"
        class="workspace-shortcut"
        type="button"
        @click="emit('navigate', shortcut.id)"
      >
        <span class="workspace-shortcut-icon" aria-hidden="true">{{ shortcut.icon }}</span>
        <span>
          <strong>{{ shortcut.title }}</strong>
          <small>{{ shortcut.description }}</small>
        </span>
      </button>
    </div>
    <div ref="content" class="workspace-stack"></div>
  </section>
</template>
