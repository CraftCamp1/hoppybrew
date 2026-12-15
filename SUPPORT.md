# Getting help with HoppyBrew

HoppyBrew is a self-hosted hobby project. There is no paid support and no
guaranteed response time, but questions and reports are welcome.

HoppyBrew is maintained in spare time; issues are usually looked at about once
a week, often at the weekend. Bugs with clear steps to reproduce come first.

## Before you ask

- **Setting it up**: the [Quick Start](README.md#quick-start) runs a released
  image with [`docker-compose.example.yml`](docker-compose.example.yml), with
  nothing to build. To run the app from source instead, follow
  [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md). Configuration is documented in
  [`.env.example`](.env.example).
- **Development**: [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md), including its
  Troubleshooting section.
- **Known problems and plans**: search the
  [open and closed issues](https://github.com/hoppybrew/hoppybrew/issues?q=is%3Aissue)
  first; your question may already have an answer.

## Asking a question or reporting a bug

Questions, ideas and "how do I…" go to
[GitHub Discussions](https://github.com/hoppybrew/hoppybrew/discussions). What
is planned is in the [roadmap](ROADMAP.md).

Open an [issue](https://github.com/hoppybrew/hoppybrew/issues/new/choose) and pick
the template that fits. For a bug, say which version you run (shown on the
`/health` endpoint and in the release you deployed), how you deployed it, what
you did, what you expected and what happened instead. Leave out passwords,
tokens and anything else private: issues are public.

## Security problems

Do **not** open a public issue. Follow [SECURITY.md](SECURITY.md).

## Conduct

Everyone taking part is expected to follow the
[Code of Conduct](CODE_OF_CONDUCT.md).
