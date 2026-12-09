# Deal Hunter

A small bot that watches Indian deal communities for loot deals and price errors, checks each one against **your wishlist** (description + example photos + budget) using a free AI API, and pings you on **Telegram**.

```
deal feeds (Desidime, r/dealsindia, Telegram channels)
        │  every ~10 min
        ▼
 free filter: keywords + budget + not already seen
        │  only the few survivors
        ▼
 AI check (Gemini / Grok): "is this really the kind of thing I want?"
        │
        ▼
 Telegram alert with price, match %, link
```

## 1. Setup (about 10 minutes)

You need Python 3.10+.

```bash
cd deal-hunter
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

### Telegram bot (free)
1. In Telegram, open **@BotFather** → `/newbot` → follow the prompts → copy the token into `.env` as `TELEGRAM_BOT_TOKEN`.
2. Open your new bot, press **Start**, send "hi".
3. Run `python main.py --get-chat-id` → put the number it prints in `.env` as `TELEGRAM_CHAT_ID`.
4. Run `python main.py --test-telegram`. You should get a message.

### AI key (free tier)
- **Gemini:** create a key at https://aistudio.google.com/apikey → in `.env` set `LLM_PROVIDER=gemini` and `LLM_API_KEY=...`
- **Grok:** key from https://console.x.ai → `LLM_PROVIDER=grok`, `LLM_API_KEY=...`. Free credits depend on xAI's current promotions, so check your console.
- Anything OpenAI-compatible works via `LLM_PROVIDER=openai_compat` plus `LLM_BASE_URL` and `LLM_MODEL`.
- Check it works: `python main.py --test-llm`

Model names get retired often. If `--test-llm` says the model isn't found, set `LLM_MODEL=` in `.env` to a current one from the provider's docs.

Free tiers allow only a handful of requests per minute, which is why the bot waits `LLM_SECONDS_BETWEEN_CALLS` between calls and only sends the AI deals that already passed the free keyword/price filter. Google says free-tier prompts may be used to improve its products, so don't use personal photos as references.

### Your wishlist
Edit `wishlist.yaml` (three examples are included). For each item give a description, max price, keywords, and optionally 1–3 example photos in `images/`. The keywords matter most: they're the free filter that decides what even reaches the AI.

## 2. Run it

```bash
python main.py --dry-run --once   # try it: prints alerts to the console, sends nothing
python main.py                    # run forever, alerts go to Telegram
```

On first run you may get a few alerts for deals already live. Posts older than `MAX_DEAL_AGE_HOURS` (default 12) are ignored.

## 3. Hosting options

**Your laptop:** simplest. It only works while the laptop is on and online.

**GitHub Actions (free, no server):** a ready workflow is in `.github/workflows/scan.yml`. Push this folder to a **private** repo, add secrets `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `LLM_API_KEY` (and optionally variables `LLM_PROVIDER`, `LLM_MODEL`). It runs every ~15 min; GitHub can delay runs, and some sites may block GitHub's IPs.

**Railway:** push to GitHub → Railway → New Project → Deploy from repo. Add the `.env` values as Variables. The `Procfile` starts it as a worker. Railway's free offering is a limited trial credit, so check current pricing. Add a Volume mounted at `/data` and set `DB_PATH=/data/seen.db`, otherwise every redeploy forgets what it already alerted and you'll get repeats.

**Docker:** a `Dockerfile` is included.

## 4. Tuning

| Problem | Fix |
|---|---|
| Too many irrelevant alerts | Tighten `keywords`, add `exclude` words, raise `MIN_CONFIDENCE`, write a more specific `description` |
| Missing deals you wanted | Add more keyword variants (brand names, "tws", "neckband"), lower `MIN_CONFIDENCE` |
| `deferred` count keeps rising | You're hitting the AI rate limit. Raise `LLM_SECONDS_BETWEEN_CALLS`, narrow keywords, or switch to a model with more free quota |
| A source always fails | Open its URL in a browser. Remove it from `config.yaml` or fix the URL. Other sources keep working |

To add sources, edit `config.yaml`: any RSS/Atom URL, or a public Telegram channel (`type: telegram`, `channel: name`).

## 5. Honest limitations

- It reads deal *feeds*, not Amazon/Flipkart pages. It finds what communities post; it won't discover a pricing error nobody has posted.
- Price detection is from text (₹/Rs patterns). It can be wrong, which is why alerts say "verify on the shop page".
- The default feed URLs are standard ones, but I couldn't test them live when building this. If one fails, the log says so.
- Reddit sometimes blocks cloud/datacenter IPs. Running from your home connection avoids that.
- Loot deals can sell out in minutes. A 10-minute interval is a good balance; going much faster risks getting blocked.

## Project layout

```
main.py             entry point + CLI flags
wishlist.yaml       what you want  (edit this)
config.yaml         where to look  (edit this)
.env                keys and settings (copy from .env.example)
dealbot/
  sources.py        RSS + Telegram-channel fetchers
  pricing.py        pulls ₹ amounts out of text
  matcher.py        free keyword/budget filter
  llm.py            Gemini + OpenAI-compatible (Grok etc.) clients
  pipeline.py       one scan cycle
  notifier.py       Telegram alerts
  storage.py        SQLite "already seen" memory
tests/test_basic.py  python tests/test_basic.py
```

## Ideas for next steps
- Track specific product pages with a price-history API (e.g. Keepa for Amazon) and alert when the price falls under budget.
- Let you add wishlist items by messaging the bot photos.
- A "daily digest" mode instead of instant alerts for low-priority items.
