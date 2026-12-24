# Twiggy Genie

Order food by chatting. Genie finds dishes that fit your diet, allergies and budget, shows you the order, and places it only after you say yes.

**Live:** https://twiggy-genie-g0uv.onrender.com
**MCP server:** `https://twiggy-genie-g0uv.onrender.com/mcp`

The free server sleeps when nobody uses it. The first visit can take about a minute.

![Genie suggesting lunch and preparing an order](docs/chat.png)

Built for India AI Open, Round 2 (AI Engineer, Build). There are three parts: a food ordering backend, an MCP server with 9 tools, and Genie, a web agent that uses the same MCP tools. See [ARCHITECTURE.md](ARCHITECTURE.md) for how it works and why.

## Try it

| Way | How |
| --- | --- |
| No account | Click **Try it without an account**. You get a new vegetarian user in Bengaluru with a peanut allergy. |
| Test login | Email `demo@example.com`, password `genie-demo-2026`. Everyone shares this account, so you may see another person's chat. |
| Own account | Click **Sign up** and choose your diet, allergies, city and budget. |

Some messages to try:

- `Something spicy under ₹300`, then `the first one`, `make it two`, `yes`
- `I want lemon rice` with a peanut allergy. Genie refuses and says why.
- `kuch meetha dikhao` after choosing Hinglish at the top
- Press the microphone (best in Chrome) and say what you want

## Get a test token for the MCP server

```bash
curl -X POST https://twiggy-genie-g0uv.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

The answer is `{"token": "..."}`. Every call makes a new user with that profile. The token works for 7 days.

To use it in MCP Inspector:

1. Run `npx @modelcontextprotocol/inspector`.
2. Choose **Streamable HTTP** and enter the MCP address above.
3. Add the header `Authorization` with the value `Bearer <token>`, and connect.

| Tool | What it does |
| --- | --- |
| `search_restaurants` | Finds safe dishes by words, cuisine, veg, price, rating, time and spice |
| `get_menu` | Shows one restaurant's menu and which dishes this user may order |
| `add_to_cart` | Adds a dish, or refuses with a reason |
| `update_cart_item` | Changes a quantity; 0 removes the dish (extra tool) |
| `view_cart` | Shows the cart |
| `preview_order` | Shows the final order and gives a confirmation id for 10 minutes |
| `place_order` | Places the order; needs a valid confirmation id |
| `track_order` | Shows the status |
| `cancel_order` | Cancels, until the restaurant starts cooking |

## Run it on your computer

You need Python 3.12, a Postgres database (for example, a free one from neon.tech) and a Gemini key from aistudio.google.com.

```bash
git clone https://github.com/SrinivasaSupreeth/twiggy-genie.git
cd twiggy-genie
cp .env.example .env            # then fill in the values
cd backend
pip install -r requirements.txt
python -m app.seed              # makes the tables, loads 120 restaurants and 3,000 dishes
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. The API pages are at `/docs`.

```bash
python -m pytest -q             # 87 tests, from the backend folder; no Gemini key needed
```

## Feature status

| Requirement | Status | Notes |
| --- | --- | --- |
| M1 Login and profile | Done | Argon2 passwords, 7-day tokens, every cart and order belongs to one user |
| M2 Commerce API | Done | Filters, delivery time from cooking and distance, order simulator, closed restaurants refuse |
| M3 MCP server | Done | Typed tools, a token for each user, tested with MCP Inspector |
| M4 Genie agent | Done | Many-turn chat, one question when unclear, always a preview and a "yes" |
| M5 Guardrails in code | Done | Allergies, diet, second yes above ₹2,000, restaurant descriptions never reach the AI |
| M6 Evals | Done | See below |
| G1 Streaming and tool trace | Done | Click a step to see what was sent and received |
| G2 Memory of past orders | Done | Ask for "the usual" |
| G3 Live tracking | Done | Status is pushed into the chat |
| Bonus: Hinglish | Done | Also Hindi and the local language of each city |
| Bonus: voice | Done | Uses the browser's own speech tools |
| Bonus: time and weather | Done | Three fitting dishes at the start of a chat |
| Bonus: group orders | Not built | Every friend's allergies must be checked in one cart; too risky for the time left |

**Known limits**

- Delivery time uses straight-line distance from the city centre, not the typed address.
- We can only check the seven allergens in the dataset. For any other allergy, the preview shows a warning.
- The order simulator is fast on purpose: an order is "delivered" after 5 minutes.
- The free Gemini plan has limits. If a model is slow or busy, Genie tries the next one.
- Voice depends on the browser. Some devices have no voice for some languages.

## Evals

`evals/run_evals.py` plays a real customer from start to finish. It uses 27 of the 40 sample requests (all 13 different texts) and 2 of my own. A judge written in plain code checks every cart and order against the dataset.

<!-- evals:start -->
Run on 24 December 2026 with `python evals/run_evals.py`. 29 of 29 requests finished, 52 messages.

| Measure | Result |
| --- | --- |
| Task success | 29 of 29 (100%) |
| Constraint violations | 0 |
| Average tool calls | 2.8 per request |
| Time for one reply | 7.6 s average, 5.8 s middle, 15.8 s slow end (95%) |
| Cost at paid prices | $0.0054 per request (we use the free plan) |
<!-- evals:end -->

Each request: [evals/RESULTS.md](evals/RESULTS.md). To run it, start the app, then run `python evals/run_evals.py` from the project folder.

**One failure, and what I changed.** My first full run passed 28 of 29 ([first run](evals/RESULTS_first_run.md)). The failure was "order from Spice House 7". That restaurant does not exist, and the search tool said so. But Genie quietly put a dish from Spice Kitchen 79 in the cart. The prompt already told it to say when nothing matches, so I moved the rule into code: if a name the user typed does not exist, `add_to_cart` is refused in that reply. Genie must tell the user first and let them choose.

**Limits of these evals.** The AI does not answer the same way every time, so another run can give a different number. If the free Gemini plan is busy, the script waits a minute and starts that request again. This happened once in each full run. The waiting is not part of the time in the table. For requests that should be refused, the judge looks for words like "no" or "contains"; it cannot judge how good the explanation is.

## AI usage log

I used Claude through the whole project. This is who did what.

| Part | What AI did | What I did |
| --- | --- | --- |
| Code | Wrote most of the code and tests with me, one step at a time | Chose what to build, ran every step, and tested it by hand |
| Setup | Suggested the commands | Set up GitHub, the Python environment, Neon and Render |
| Dataset | Counted rows and looked for hidden instructions | Noticed that prices are not realistic (chicken cheaper than dosa) |
| Speed | Found the slow retry code and wrote the fix | Found the problem: my first real test took about 10 minutes |
| Language | Wrote the code | Saw Genie answer in Hinglish, and had the idea of languages by city |
| Evals | Wrote the script, and the fix for the failure | Ran it with the real Gemini and printed the failed chat |
| Documents | Wrote the first draft of this README and ARCHITECTURE.md | Checked them against the project |

**Where I did not trust AI:** safety. Genie's AI never decides if a dish is safe or if the user said yes. Code does.

## Folders

```
backend/app/      the server: shop rules, MCP tools, Genie
backend/static/   the web page
backend/tests/    tests that need no AI
evals/            the eval script, its judge and the results
data/             the organisers' dataset
```

Weather data by [Open-Meteo.com](https://open-meteo.com/).
