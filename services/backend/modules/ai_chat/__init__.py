"""The AI chat (docs/ai-chat.md): a brewer asks, an AI the admin connected answers.

- ``settings``: which provider, with which key; the only code that reads the key.
- ``transport``: the only way out to a provider: checked addresses, no
  redirects, limits on time and size.
- ``providers``: what each provider's API looks like on the wire.
- ``prompt``: the standing instructions.
- ``tools``: what the AI may read.
- ``proposals``: the one thing it may suggest, and saving it when a person accepts.
- ``chats``: stored conversations and the daily count.
- ``turn``: one question and its answer, from the browser's request to its end.
- ``photo_reading``: a photo of the Tasting Journal, read into suggested fields.
- ``photo_consent``: who agreed that their photos may go to this provider.
"""
