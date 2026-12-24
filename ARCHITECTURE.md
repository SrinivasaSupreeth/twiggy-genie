# Architecture

One idea shapes this project: **the AI suggests, the code decides.** The AI understands what the user wants. Plain code checks every safety rule, so a wrong or tricked AI still cannot place a bad order.

## The parts

```mermaid
flowchart TD
    Page[Web page: chat, cart, voice] -->|message| Genie[Genie agent<br/>genie.py]
    Page -->|cart, profile, tracking| API[REST API<br/>main.py]
    Genie <-->|chat and tool requests| LLM[Gemini]
    Genie -->|user's token| MCP[MCP server at /mcp<br/>mcp_server.py]
    Other[Other AI apps, for example MCP Inspector] -->|user's token| MCP
    MCP --> Shop[Shop rules<br/>shop.py]
    API --> Shop
    Shop --> Safety[Safety check<br/>safety.py]
    Shop --> DB[(Postgres on Neon)]
```

All parts run in one FastAPI app on Render. Both doors, REST and MCP, lead to the same `shop.py`, so no caller can skip a rule. Genie has no private shortcut: it calls `/mcp` over HTTP with the user's own token, like any other AI app.

| File | Job |
| --- | --- |
| `main.py` | REST endpoints, chat stream, web page |
| `mcp_server.py` | The 9 tools and the token check for `/mcp` |
| `genie.py` | The agent loop, the prompt, and the rules around the AI |
| `shop.py` | Search, menu, cart, preview, order, tracking |
| `safety.py` | One function that says why a user must not get a dish |
| `moment.py` | Suggestions by time and weather, with rules and no AI |
| `auth.py`, `profile.py` | Passwords, tokens, and cleaning the profile |
| `models.py`, `schemas.py`, `seed.py` | Tables, shapes of tool answers, loading the dataset |

## How an order happens

1. The user writes "chicken biryani for two".
2. Genie sends the chat and the list of tools to Gemini. Gemini asks for a search.
3. Genie runs the tool through MCP and gives the result back. This repeats for `add_to_cart` and `preview_order`.
4. `preview_order` saves the exact cart with a confirmation id that works for 10 minutes. The code keeps this id.
5. Genie shows the preview and asks. Nothing is ordered yet.
6. The user says "yes". Code checks that it is a clear yes, right after the preview. Only then may `place_order` run, with the id that the code kept.
7. Above ₹2,000, `place_order` does not order. It returns a second id, and the user must say yes again.

## Why the confirmation id lives in code

A prompt is a request; an AI can forget it or be tricked. Code is always followed. There are two locks:

- **In `shop.py`, for every AI app:** the id must exist, belong to this user, be unused, not be expired, and match the cart exactly. All dishes are checked for safety again. The database also allows only one order for each id.
- **In `genie.py`, for our agent:** `place_order` is blocked unless the user's newest message is a clear yes to the newest preview. The AI's own id is ignored; the code uses the one it kept.

## How Genie decides to ask or act

- It **asks one question** when it cannot tell what food is wanted ("something nice") or what "it" means ("make it two" with an empty cart).
- It **acts** when there is something to search for: a cuisine, dish, taste, price or time.

This decision is in the prompt, because understanding language is what the AI is good at. A wrong decision here is harmless: the worst result is one extra question, or a preview that the user refuses.

## Guardrails

| Risk | What stops it |
| --- | --- |
| Allergy or diet | `check_dish` runs in search, when adding, in the preview and when ordering |
| Hidden instructions in restaurant data | Descriptions are never sent to the AI or returned by any tool |
| Order without permission | The confirmation id and the yes check |
| Expensive order | Search uses the user's budget, the preview warns, and ₹2,000 needs a second yes |
| Closed restaurant | Refused when adding and when ordering |
| A name that does not exist | `add_to_cart` is refused until the user is told and chooses |
| Another user's data | The user always comes from the token, never from what the AI writes |
| Double click | The cart row is locked, so the same id cannot order twice |

## Data model

```mermaid
erDiagram
    RESTAURANTS ||--o{ DISHES : has
    USERS ||--o| CARTS : has
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : "is in"
    USERS ||--o{ CONFIRMATIONS : gets
    CONFIRMATIONS ||--o| ORDERS : allows
    USERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    USERS ||--o| CHATS : has
```

- A confirmation keeps a copy of the cart, so we can see if anything changed after the preview.
- An order item keeps the dish name and price, so old orders stay correct if the menu changes.
- The dataset ids (`R001`, `D0001`) are kept as they are.

**Delivery time** = cooking time + 2.5 minutes for each km in a straight line (about 24 km per hour).

**Order simulator:** the status comes from the time since the order: accepted after 30 seconds, preparing after 90, out for delivery after 180, delivered after 300. No background job is needed, so it still works after the free server sleeps.

## Trade-offs

| I chose | Instead of | Why | The cost |
| --- | --- | --- | --- |
| One app for everything | Separate services | One thing to deploy and explain | Parts cannot grow separately |
| My own agent loop | LangGraph or an agent SDK | About 100 lines, and I control the moment before `place_order` | I handle streaming and errors myself |
| Genie uses MCP over HTTP | Calling `shop.py` directly | Same path and same checks as other AI apps | A little slower |
| Plain HTML and JavaScript | React | No build step, one deploy | Less structure if the page grows |
| Postgres | MongoDB | Users, carts and orders are linked, and locks stop double orders | Tables must be changed with care |
| Small, fast Gemini models | One bigger model | Free, and quick enough to chat | Weaker at hard requests, so rules must be in code |
| The user picks the language | The AI guesses it | It once answered English in Hinglish | One extra choice on the screen |
| Voice in the browser | A paid speech service | Free, no extra key | Quality depends on the browser |

## Speed

The first real test took about 10 minutes, because the code waited 60 seconds for a slow model and then tried again. Now it waits at most 12 seconds, moves to the next model, and leaves a slow one alone for 2 minutes. The current numbers are in the [README](README.md#evals).

## With more time

- Turn the typed address into a map position, for a better delivery time.
- Limit how many messages one user can send, to protect the free Gemini plan.
- Group orders, with everyone's allergies checked.
