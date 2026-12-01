<script setup>
import { onMounted, ref } from "vue";

const props = defineProps({
  element: { type: Object, required: true },
  componentClass: { type: String, required: true },
});

const host = ref(null);

onMounted(() => {
  host.value.appendChild(props.element);
});
</script>

<template>
  <div ref="host" class="ui-preserved-node" :class="componentClass"></div>
</template>
