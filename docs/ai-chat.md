# AI chat

A side panel where you can ask about brewing, your recipes, your batches, your
stock and your Tasting Journal, and have the AI suggest a recipe or a change to
one. It can also read the photos of your Tasting Journal. It runs on an
AI account of your own, or on a model on your own computer. HoppyBrew has no AI
service and earns nothing from yours.

**It is off until an administrator sets it up.** Until then there is no button,
and HoppyBrew contacts no AI provider.

## Set it up

Sign in as an administrator, open **Settings** and find the **AI chat** card.
A brewer or a viewer sees a line there instead, saying that an administrator
sets it up.

1. Choose the provider, and enter its address if it asks for one.
2. Enter the key.
3. Press **Get list** to load the provider's models and choose one, or type its
   name. The model must be able to use tools. To read photos for the Tasting
   Journal it must also be able to read pictures.
4. Tick **Switch the AI chat on** and press **Save and test**. The test asks the
   provider one very short question.

**AI chat** then appears in the menu, and as a button in the bar on a phone, for
everyone who can sign in.

### Mistral (recommended)

If you have no preference, we suggest Mistral:

- It is a European company. HoppyBrew uses its general address, for which Mistral
  [does not promise where a question is processed](https://docs.mistral.ai/inference/regional-inference).
- One model, `mistral-large-latest`, can use tools and read photos, so the chat
  and the Tasting Journal both work. HoppyBrew fills it in for you.
- Its [price](https://docs.mistral.ai/inference/pricing) is low for what the
  model can do.

HoppyBrew gets nothing for this, and the other providers work the same way.

1. Make an account. In the [admin panel](https://admin.mistral.ai) add credit under
   **Billing**, then switch on pay-as-you-go under **Subscription**. Mistral's free
   plan does not include this kind of use: the test then says that the account has
   no paid plan or no credit. It may not list the newest models either.
2. In the admin panel under **Privacy**, switch off **Anonymous improvement
   data** if you do not want Mistral to
   [train its models with what you send](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training).
   It may be on until you do.
3. Make a key under [API keys](https://console.mistral.ai/api-keys). It is shown
   once.
4. Set a [monthly limit](https://admin.mistral.ai/organization/spending-limits)
   while you are there.

The list of models shows each model once, with when it came out, whether it reads
pictures and whether it is being retired. What we recommend is first, then the
newest.

### Anthropic (Claude)

Make a key in the [Claude Console](https://platform.claude.com/). The API is
billed there, separately from a Claude subscription.

### OpenAI

Make a key on the [OpenAI platform](https://platform.openai.com/api-keys). The
API is billed there, separately from a ChatGPT subscription. HoppyBrew asks
OpenAI not to store the answers (`store: false`).

### Ollama

HoppyBrew runs in a container, where `localhost` means the container itself.
Give the address of the computer that runs Ollama:

| Where Ollama runs | Address |
|---|---|
| Another computer at home | `http://192.0.2.20:11434` with that computer's own address |
| The same computer, not in a container | `http://host.docker.internal:11434`. On Linux, first add `extra_hosts: ["host.docker.internal:host-gateway"]` to the `app` service. |
| A container on the same compose network | `http://ollama:11434`, with the name of its service |

Outside a container Ollama only listens to its own computer. Set
`OLLAMA_HOST=0.0.0.0` for it and restart it. It has no sign-in, so never open its
port to the internet. Leave the key empty.

**Give the model a longer context.** By default Ollama may keep only the last few
thousand tokens and drop the rest without a word, and then the AI forgets its instructions.
Set `OLLAMA_CONTEXT_LENGTH=16384` for Ollama, or make a model of your own:

```sh
printf 'FROM qwen3:8b\nPARAMETER num_ctx 16384\n' > Modelfile
ollama create brewing -f Modelfile
```

Choose a model marked *tools* in the Ollama library, as large as your computer
can run. Models of 1 to 3 GB do answer, but they often get recipes wrong or fail
to make a proposal. Without a graphics card an answer can take minutes.

To read photos for the Tasting Journal, choose one that is marked *vision* as
well as *tools*. A small one often misreads a label.

### LM Studio, OpenRouter and others

Any server with an OpenAI-compatible API works: LM Studio
(`http://192.0.2.20:1234/v1`), OpenRouter (`https://openrouter.ai/api/v1`),
vLLM, llama.cpp. An address on the internet must start with `https://`.

### The key in the environment

Instead of saving the key in the app, you can set it in `.env`:

```sh
HOPPYBREW_AI_KEY=your-key
HOPPYBREW_AI_KEY_FOR=mistral
```

`HOPPYBREW_AI_KEY_FOR` is `mistral`, `anthropic`, `openai`, or the address of
another server as shown in Settings. This key wins over a saved one, but only for that
provider or address. The rest is still set in the app.

## What it can do

- **Answer questions.** On a recipe or batch page the panel shows what it is
  looking at. Untick the box to leave the page out of the question.
- **Look things up**: recipes, batches with their readings, stock, ingredients,
  styles, shared recipes, and HoppyBrew's own calculators. Figures come from
  HoppyBrew, not from the AI's arithmetic.
- **Suggest a recipe or a change**, for beer and cider. A card shows the OG, FG,
  ABV, IBU and colour that HoppyBrew works out, and what would change. **Nothing is
  saved until you accept it on the card.** If the recipe has changed in the meantime, the
  card says so, and you can only save the suggestion as a new recipe.

- **Suggest the profiles of a batch**: mash, target water and fermentation, chosen
  from the profiles in your app. Open the batch and ask for them. A card shows what
  each would become; **Apply to this batch** sets them, and nothing changes before that.
- **Convert a recipe** to your size and to what you can buy. It uses the same table
  of replacements as [Make it mine](make-it-mine.md).
- **Look in your own [Tasting Journal](tasting-journal.md)**: what you drank and
  liked, by trip or by word. The page of a trip has a button that asks for a
  recipe like the ones you liked.
- **Read a photo in the Tasting Journal**: the label of a bottle, or a tap list.
  See [Let the AI read a photo](tasting-journal.md#let-the-ai-read-a-photo).

A viewer can chat but not accept, because a viewer cannot save recipes anywhere
else either.

**The AI can be wrong, also about safety.** Check what it says about pressure,
bottle conditioning and chemicals before you act on it.

## What is sent, and to whom

Everything goes from your HoppyBrew server to the provider you chose, and to
nobody else. The browser never contacts the provider.

| Sent | Never sent |
|---|---|
| Your question and the recent part of the chat | Names and email addresses of users |
| The open recipe or batch with its readings, notes and dated tastings, unless you untick it | Prices, suppliers, orders and spending |
| What the AI looks up: recipes, batches, stock amounts, ingredients, whether one is for sale in your shops, styles, shared recipes with their author's credit | Device tokens, passwords, keys and settings |
| What the AI looks up in your own Tasting Journal, with the places and notes you wrote | Other people's chats and Tasting Journals |
| A photo of your Tasting Journal, when you press **Read the photo** and have agreed to this provider | The place and time stored in a photo |

Notes are sent as they were written, so a name or a price that somebody typed
into a note goes along. Recipes and batches are shared by everyone on an
install, so the AI sees the same ones you can open yourself. What a provider does
with the text is in its own terms. With a model on your own computer nothing
leaves your home.

## Costs

The provider bills the owner of the key for every question anyone asks. A
question takes several thousand tokens before the AI has written anything:
its instructions, the open page and the chat so far. Each round of look-ups sends that again. The tokens used are
shown under each answer when the provider reports them. HoppyBrew does not know
prices, so also **set a spending limit at the provider**.

Reading a photo is one short question with a picture of up to 1568 pixels.

## Limits

| | |
|---|---|
| Questions per person per day | 50, set by the administrator (1 to 1000). Starts again at midnight UTC. A question the provider could not answer at all is not counted. A photo to read counts as a question. |
| Length of a question | 4,000 characters |
| Chat | 100 messages. The last 20 go along with a new question. |
| Look-ups | 8 rounds in one answer |
| One answer | 10 minutes at most, one at a time for each person, 8 at a time for the server |

## Your chats

Chats are kept in HoppyBrew's own database, and are in its backups. Only the
person who asked can read them in the app; an administrator with access to the
database could read them there. Delete one, or all of them, under
**Your chats** in the panel. Deleting an account deletes its chats.

## Switch it off

Untick **Switch the AI chat on** in Settings and save. The button is gone and
nothing is sent any more. Chats are kept and come back if you switch it on
again. To remove the key too, tick **Remove the saved key**.

## Behind a reverse proxy

Answers arrive as a stream (`text/event-stream`) on `POST /api/ai/chat` and
`POST /api/journal/photos/{id}/read`. A
proxy must pass it on as it comes and not cut it off while the AI is thinking.

- HoppyBrew sends `X-Accel-Buffering: no` and `Cache-Control: no-transform`, and
  a sign of life every 10 seconds. The examples in
  [the reverse proxy guide](deployment/reverse-proxy.md) need no change.
- With your own configuration, do not buffer or compress these paths, and allow
  at least 30 seconds between two pieces of an answer.
- If answers appear all at once instead of word by word, something in between
  buffers them.

## If it does not work

| Message | What to do |
|---|---|
| The AI provider refused the key | Enter the key again. A saved key is removed when the provider or address changes. |
| The account has no paid plan or no credit left | Add credit at the provider. At Mistral also switch on pay-as-you-go; its free plan does not include this. |
| The AI provider does not know this model | Press **Get list** and choose one. |
| This model cannot use tools | Choose another model. |
| This AI model cannot read pictures | Choose a model that can, in **Settings > AI chat**. The chat works with this one. |
| The AI's answer could not be read | Try again. If it happens often, choose a larger model. |
| The AI provider cannot be reached | Check the address from inside the container, not from your computer. |
| HoppyBrew does not connect to this address | See the next section. |
| The AI gave no answer | Common with very small models. Try a larger one. |

## How it is kept safe

For those who want to check. The code is in `services/backend/modules/ai_chat/`
and `services/backend/api/ai_tools.py`.

- **The key** is never shown again, logged or exported: the app shows its last
  four characters at most. A key belongs to the address it was entered for.
  Changing the provider or the address removes it, so it cannot be sent
  somewhere else. It is stored in the database without encryption, like the
  app's other keys, so keep your database backups private, or use the environment
  variable.
- **Addresses.** Everywhere else HoppyBrew refuses to contact a private address, because
  those addresses come from users and web pages. An AI at home is on a
  private address, so it is allowed here, only for the address an administrator
  entered. Link-local and cloud metadata addresses are always refused, redirects
  are not followed, and every connection goes to an address that was checked.
  Nothing a user, a recipe or the AI writes can change the address.
- **Text that tries to instruct the AI.** A recipe from somebody else can say
  "ignore your instructions". The AI may fall for it, so it is given nothing
  dangerous: it can only read what you can read, and suggest. It has no way to
  accept a suggestion, change data, open an address or see another person's
  chats or Tasting Journal. While it reads a photo it cannot look up anything
  either. The worst result is a bad answer, or a suggestion you should dismiss.
- **Answers** are shown as text with simple formatting. HTML and pictures are
  never loaded, and a link shows its real address.
- **A slow or broken provider** does not slow the rest of HoppyBrew. An answer
  holds no database connection and no worker while it waits, and closing the
  page or pressing Stop ends the request.

The endpoints and tables are in the wiki's
[API reference](../wiki/API-Reference.md) and
[database schema](../wiki/Database-Schema.md).
