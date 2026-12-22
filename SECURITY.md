# Security Policy

## Reporting a vulnerability

Please report security problems privately through GitHub Security Advisories:
on the repository's **Security** tab choose **Report a vulnerability**
([direct link](https://github.com/hoppybrew/hoppybrew/security/advisories/new)).
Include the version you run (shown on the `/health` endpoint), how you deployed
it, the steps to reproduce and the impact you see.

**Please do not open a public issue for a vulnerability.** If you cannot use a
private advisory, open an issue that only asks a maintainer to contact you,
with no details of the problem.

<!-- Owner decision (#358): GitHub's private vulnerability reporting must be
     switched on (Settings > Code security) when the repository goes public;
     it is not available while it is private. Do not add a personal email. -->

HoppyBrew is maintained in spare time. Reports are read and answered as soon
as possible, and a fix is released before the details are published.

## Supported versions

Only the latest release gets security fixes. Upgrade by pulling the newest
image tag; see [UPGRADE_AND_ROLLBACK.md](documents/guides/UPGRADE_AND_ROLLBACK.md)
once it is in the tree, or the release notes.

| Version        | Supported |
| -------------- | --------- |
| latest release | yes       |
| older releases | no        |

## Running HoppyBrew safely

HoppyBrew is self-hosted: you run it, so part of its security is in your hands.

- Set a long random `SECRET_KEY` and a strong `DATABASE_PASSWORD` in `.env`.
  The app warns at startup when it sees a placeholder value from the example
  files.
- Keep sign-in on. The first start creates the admin account; change its
  password if it was generated, and give other people viewer accounts unless
  they need to edit.
- Put the app behind a reverse proxy with HTTPS if it is reachable from
  outside your home network, and do not expose the database port.
- Give devices (iSpindel and similar) their own device tokens, and revoke a
  token you no longer use.
- The AI chat is off until an administrator connects a provider. Its key is
  stored unencrypted in the database, so keep backups private, and set a
  spending limit at the provider. A model server at home, such as Ollama, has
  no sign-in: keep its port inside your network. See
  [docs/ai-chat.md](docs/ai-chat.md#how-it-is-kept-safe).
- Keep the image up to date, and back up the database before upgrading.

## How the project checks itself

- **Dependencies:** `pip-audit` checks the backend's pinned requirements on
  every change to them and weekly. Dependabot proposes updates weekly for the
  Python and npm packages, the Docker base images and the GitHub Actions.
- **Secrets:** gitleaks scans the commits each change adds.
- **Licences:** every dependency change is checked against an allow-list, and
  each release carries SBOMs (CycloneDX) for the source and the image.
- **Tests:** every pull request runs the backend and frontend test suites, a
  build and a smoke test of every page of the built app.
