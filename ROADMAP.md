# Roadmap

This is where HoppyBrew is heading. It is a plan, not a promise: HoppyBrew is
maintained in spare time, so items move when there is time for them, and the
order can change. What has already shipped is in the [changelog](CHANGELOG.md).

Ideas and wishes are welcome. Start a thread in
[GitHub Discussions](https://github.com/hoppybrew/hoppybrew/discussions), or
open an [issue](https://github.com/hoppybrew/hoppybrew/issues) for something
concrete. If you want to work on one of the items below, say so in an issue
first, so that two people do not build the same thing; see
[CONTRIBUTING.md](CONTRIBUTING.md).

## Now

Being worked on, or next in line:

- **Bug fixes from new users.** Reports from the first public releases come
  first, especially anything that stops an install or loses data.
- **Documentation that matches the app.** Installation, upgrade and API pages
  checked against what the code does today.
- **Issue templates as forms**, so a bug report asks for the version, how
  HoppyBrew is installed and the steps to reproduce.

## Next

Planned, not started:

- **A "Load example data" button.** Today the demo brewery is added with
  `HOPPYBREW_DEMO_DATA=true` before the first start. A button for an admin on a
  new install would make it easier to look around first.
- **A browsable ingredient library.** A new install already has a starter
  library of malts, hops, yeasts and other ingredients, but it only appears as
  suggestions in the recipe editor. A page to browse, search and edit it is
  planned.
- **Owners on profiles in the app.** Equipment, mash, water and fermentation
  profiles already record who owns them; the profile pages do not show it yet.

## Later

Wanted, but further out:

- **More import formats.** HoppyBrew imports BeerXML files and Brewfather's
  "Export all" file. Other formats, such as BeerJSON, and exports from other
  brewing apps, are on the list. Tell us in Discussions which one you need.
- **An anonymous usage ping, off by default.** An opt-in setting that sends a
  small anonymous message (for example the version) so we can see how many
  installs there are and which versions they run. It will never be on unless
  an admin turns it on, and it will never send brewing data.
- **More hydrometers.** iSpindel is supported today. Others, such as the Tilt,
  depend on interest and on someone with the device to test it.
- **Easier installs on home-server platforms**, for example an Unraid
  Community Applications template.
