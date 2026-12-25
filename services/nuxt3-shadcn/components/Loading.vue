<script>
import { tx } from '@/lib/translate'

export default {
  props: {
    title: {
      type: String,
      default: tx('Loading'),
    },
  },
}
</script>

<template>
  <div>
    <div class="spinner-border text-primary" role="status">
      <span class="visually-hidden">Loading...</span>
    </div>
    {{ title }}...
  </div>
</template>
