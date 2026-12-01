<script setup>
defineProps({
  id: { type: String, required: true },
  label: { type: String, required: true },
  icon: { type: String, required: true },
  active: { type: Boolean, default: false },
});

defineEmits(["navigate"]);
</script>

<template>
  <a
    :href="`?workspace=${encodeURIComponent(id)}`"
    class="ui-nav-item"
    :class="{ active }"
    :aria-current="active ? 'page' : undefined"
    @click.prevent="$emit('navigate', id)"
  >
    <span class="ui-nav-icon" aria-hidden="true">{{ icon }}</span>
    <span>{{ label }}</span>
  </a>
</template>
