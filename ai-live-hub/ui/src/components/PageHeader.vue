<script setup>
import PreservedElement from "./common/PreservedElement.vue";
defineProps({ element: { type: Object, required: true } });
</script>

<template>
  <PreservedElement :element="element" component-class="ui-page-header" />
</template>
