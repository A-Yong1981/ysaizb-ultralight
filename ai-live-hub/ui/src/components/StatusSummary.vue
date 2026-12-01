<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import EmptyState from "./common/EmptyState.vue";
import LoadingState from "./common/LoadingState.vue";
import StatusBadge from "./common/StatusBadge.vue";

const statuses = ref([]);
const loading = ref(true);
let observer;

function refreshFromLegacyStatus() {
  const source = document.querySelector(".legacy-status-source");
  if (!source) {
    statuses.value = [];
    loading.value = true;
    return;
  }

  statuses.value = [...source.querySelectorAll(".pill")].map((element) => ({
    label: element.textContent.trim(),
    state: element.classList.contains("ok")
      ? "success"
      : element.classList.contains("warn")
        ? "warning"
        : element.classList.contains("err")
          ? "danger"
          : "neutral",
  }));
  loading.value = false;
}

onMounted(() => {
  refreshFromLegacyStatus();
  const source = document.querySelector(".legacy-status-source");
  if (source && "MutationObserver" in window) {
    observer = new MutationObserver(refreshFromLegacyStatus);
    observer.observe(source, {
      attributes: true,
      childList: true,
      characterData: true,
      subtree: true,
    });
  }
});

onUnmounted(() => observer?.disconnect());
</script>

<template>
  <div class="status-summary" aria-live="polite">
    <LoadingState v-if="loading" label="正在读取运行状态…" />
    <EmptyState v-else-if="!statuses.length" label="暂时没有运行状态" />
    <StatusBadge
      v-for="(status, index) in statuses"
      v-else
      :key="`${index}-${status.label}`"
      :label="status.label"
      :state="status.state"
    />
  </div>
</template>
