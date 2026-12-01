<script setup>
defineProps({
  href: { type: String, required: true },
  label: { type: String, required: true },
  icon: { type: String, required: true },
  active: { type: Boolean, default: false },
});
</script>

<template>
  <a
    :href="href"
    :class="{ active }"
    :aria-current="active ? 'location' : undefined"
    role="listitem"
  >
    <span aria-hidden="true">{{ icon }}</span>
    <span>{{ label }}</span>
  </a>
</template>
