<script setup>
defineProps({
  label: { type: String, required: true },
  state: {
    type: String,
    default: "neutral",
    validator: (value) =>
      ["neutral", "success", "warning", "danger"].includes(value),
  },
});
</script>

<template>
  <span class="pill" :class="`status-${state}`">{{ label }}</span>
</template>
