<template>
  <div class="grid items-start lg:flex">
    <Sidebar />
    <!-- min-w-0 is essential: without it this flex/grid item defaults to
         min-width:auto and grows to its widest child (e.g. a data table),
         dragging the whole page past the viewport and defeating the inner
         overflow-x-auto wrappers. See #300.
         overflow-x-clip is a belt-and-braces guard so a stray wide element on
         any page can never make the *page* scroll sideways on mobile — wide
         content (tables, charts) scrolls inside its own overflow-x-auto wrapper,
         which sits within this pane and is unaffected. `clip` (not `hidden`)
         avoids forcing an overflow-y scroll context. -->
    <div class="p-ha-md w-full min-w-0 overflow-x-clip">
      <slot />
    </div>
  </div>
</template>
