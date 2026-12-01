<script setup>
import { onMounted, ref } from "vue";

const props = defineProps({
  elements: { type: Array, required: true },
});
const container = ref(null);

onMounted(() => {
  props.elements.forEach((element) => container.value.appendChild(element));
});
</script>

<template>
  <main ref="container" class="ui-page-container"></main>
</template>
