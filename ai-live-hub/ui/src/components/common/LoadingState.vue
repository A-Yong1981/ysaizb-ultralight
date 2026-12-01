<script setup>
defineProps({ label: { type: String, required: true } });
</script>

<template>
  <span class="status-summary-loading" role="status">{{ label }}</span>
</template>
