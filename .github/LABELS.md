# How work is tracked

What needs doing is in the [issues](https://github.com/hoppybrew/hoppybrew/issues).
Problems and wishes for the shared recipes themselves are in
[their own repository](https://github.com/hoppybrew/recipes/issues).

## Found something on the way?

While fixing one thing you often find another: a bug next door, something the
change also affects, or an idea. Do not fix it in the same pull request and do
not leave it in a comment in the code. Make an issue with the label `follow-up`:

- what it is, and where in the code
- **Affects also:** what else to look at when it is changed
- **Order:** what must be done first, if anything

Check that it is really so before you write it down. Look first whether there is
an issue already.

An **exploitable security problem** is never an issue: see
[SECURITY.md](../SECURITY.md).

## Order

- **Milestone "Next release":** collected for the next version. Changes are
  collected into few releases, not one for each.
- **Milestone "Later":** wanted, without a date.
- **Blocked by:** an issue that must wait for another one says so in its
  sidebar (Relationships). The label `blocked` is for waiting on somebody else,
  for example a new version of a library.

## Labels

| Label | For |
| --- | --- |
| `bug` | Something is wrong |
| `enhancement` | Something new, or better |
| `documentation` | The documentation |
| `accessibility` | Something that keeps people out |
| `follow-up` | Noticed while working on something else |
| `idea` | To think about; not decided |
| `needs testing` | Built, but not tried in real use yet |
| `blocked` | Waits for another issue or for somebody else's release |
| `good first issue` | Small, and explained well enough to start |
| `help wanted` | We would like somebody to take this one |

There are no priorities and no promised times: HoppyBrew is made in spare time.
