<template>
  <div>
    <!-- Why the app cannot reach the server, said once (#433). Before the
         layout, in the flow, so it pushes the whole app down rather than
         covering its header -- at 390x844 a fixed banner sat on top of the
         hamburger menu, which is the only navigation a phone has. -->
    <ApiNotice />
    <!-- A new version is waiting: the same place, for the same reason. -->
    <AppUpdateNotice />
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
    <!-- The AI chat's side panel; renders nothing while the chat is off. -->
    <AiChatPanel />
    <!-- Global, non-blocking toast overlay (rendered once for the whole app). -->
    <Toaster />
  </div>
</template>
