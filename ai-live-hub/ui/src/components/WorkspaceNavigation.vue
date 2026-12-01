<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import NavItem from "./NavItem.vue";

const items = [
  { href: "#workspace-live", label: "开播状态", icon: "●" },
  { href: "#topic-panel", label: "直播互动", icon: "✦" },
  { href: "#workspace-host", label: "主播与讲稿", icon: "◉" },
  { href: "#workspace-platform", label: "平台接入", icon: "▣" },
  { href: "#configuration-options", label: "配置管理", icon: "⚙" },
];

const activeHref = ref(items[0].href);
let observer;

onMounted(() => {
  const targets = items
    .map((item) => document.querySelector(item.href))
    .filter(Boolean);

  if (!("IntersectionObserver" in window) || !targets.length) {
    return;
  }

  observer = new IntersectionObserver(
    (entries) => {
      const visible = entries
        .filter((entry) => entry.isIntersecting)
        .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
      if (visible.length) {
        activeHref.value = `#${visible[0].target.id}`;
      }
    },
    { rootMargin: "-116px 0px -65% 0px", threshold: 0 },
  );
  targets.forEach((target) => observer.observe(target));
});

onUnmounted(() => observer?.disconnect());
</script>

<template>
  <div class="nav-items" role="list">
    <NavItem
      v-for="item in items"
      :key="item.href"
      :href="item.href"
      :label="item.label"
      :icon="item.icon"
      :active="activeHref === item.href"
    />
  </div>
</template>
