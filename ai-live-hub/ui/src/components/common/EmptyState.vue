<script setup>
defineProps({ label: { type: String, required: true } });
</script>

<template>
  <span class="status-summary-empty" role="status">{{ label }}</span>
</template>
