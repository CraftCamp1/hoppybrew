# User Onboarding

First steps for the people who use HoppyBrew and for those who want to work on
it.

## Personas

| Persona | Goals | Primary Surfaces |
| --- | --- | --- |
| **Brewer** | Write recipes, run batches, follow fermentation | The web app (role `brewer`) |
| **Viewer** | Look at recipes, batches and fermentation without changing them | The web app (role `viewer`) |
| **Admin** | Install and upgrade, manage users, back up | Docker Compose, the web app (role `admin`) |
| **Contributor** | Fix bugs, add features, improve the docs | The GitHub repository, this wiki |

## Admin: first day

1. **Install** with the [README quick start](../README.md#quick-start), or the
   same steps in the [Deployment Guide](Deployment-Guide.md).
2. **Sign in** as `admin` with the password printed once in the log
   (`docker compose -f docker-compose.example.yml logs app`), and change it
   under **My Account**.
3. **Add people** under **Users**: an account with the role `brewer` for
   yourself and anyone who brews, and `viewer` for anyone who should only look.
   There is no public sign-up; an admin creates every account.
4. **Back up** the `postgres_data` and `uploads` volumes; see the
   [Operations Runbook](Operations-Runbook.md).

While the install is new, the dashboard shows a brewer or an admin a
**Getting started** card with the first steps.

## Brewer: first steps

1. Add your equipment under **Profiles > Equipment**, so recipes use your
   volumes and efficiency.
2. Load the styles: on the empty **Styles** page, click **Load styles** (the
   beer styles need an internet connection; the cider styles come with the
   app).
3. Create a recipe under **Recipes**, then choose **Edit** to add malts, hops,
   yeast and other ingredients. The starter ingredient library appears as
   suggestions while you add ingredients. OG, FG, ABV, IBU and colour are
   estimated as you go. You can also import recipes from Brewfather
   (**Tools > Brewfather Import**) or from a BeerXML file. For a cider, choose
   **Cider** when you create the recipe: it then takes juice, sugar and
   additives, and has no mash, boil or hops. The
   [README](../README.md#cider) says what cider support covers.
4. Start a batch from the recipe and follow it through brew day (for a cider,
   the Must day) and fermentation. When you keg or bottle it, record how on the fermentation
   page: the batch moves into conditioning. To record a move to secondary,
   add a timeline note (an action) or a "Secondary" step in the fermentation
   plan.
5. Optional: connect an iSpindel under **Settings > External Devices**, and
   set up brew-day alarms on your phone under **Settings > Notifications**
   (ntfy).

To look around before you enter your own data, start a fresh install with
`HOPPYBREW_DEMO_DATA=true`; see [Try it with demo data](../README.md#try-it-with-demo-data).

## Home Assistant (optional, experimental)

1. Set `HOPPYBREW_HOME_ASSISTANT=true` in `.env` and restart the app.
2. Create a `viewer` account for Home Assistant and get a token for it from
   `POST /api/auth/token`.
3. Copy the `sensor:` snippets from
   [`homeassistant_config_example.yaml`](../homeassistant_config_example.yaml),
   point `resource:` at your HoppyBrew address and put the token in the
   `Authorization` header.
4. Restart Home Assistant and check the sensors.

A token lasts `ACCESS_TOKEN_EXPIRE_MINUTES` (7 days by default), so the token
in Home Assistant has to be renewed when it expires. See
[HOMEASSISTANT_INTEGRATION.md](../documents/features/HOMEASSISTANT_INTEGRATION.md).

## Contributor: first day

1. Read [CONTRIBUTING.md](../CONTRIBUTING.md) and the
   [Development Guide](Development-Guide.md).
2. Clone the repository and start the stack from source:
   ```bash
   git clone https://github.com/hoppybrew/hoppybrew.git
   cd hoppybrew
   cp .env.example .env    # then set SECRET_KEY and DATABASE_PASSWORD
   docker compose up -d --build
   ```
   The app is at <http://localhost:3010/>; sign in as `admin` with the
   password from `docker compose logs app`.
3. For hot reload, run the API and the Nuxt dev server as two processes; see
   [DEVELOPMENT_GUIDE.md](../DEVELOPMENT_GUIDE.md#how-the-app-is-served).
4. Before opening a pull request, run `make backend-test` and, in
   `services/nuxt3-shadcn`, `yarn lint` and `yarn test:unit`.

## Troubleshooting

See [Troubleshooting](Troubleshooting.md). Questions go to
[GitHub Discussions](https://github.com/hoppybrew/hoppybrew/discussions), bugs to
the [issue tracker](https://github.com/hoppybrew/hoppybrew/issues); see
[SUPPORT.md](../SUPPORT.md) first.
