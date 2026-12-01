<script setup>
import PageContainer from "./components/PageContainer.vue";

defineProps({
  sections: { type: Object, required: true },
});
</script>

<template>
  <PageContainer :sections="sections" />
</template>
