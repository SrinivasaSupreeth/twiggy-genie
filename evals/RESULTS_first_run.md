# Eval results

Run on 24 December 2026 with `python evals/run_evals.py`. 29 of 29 requests finished, 52 messages.

| Measure | Result |
| --- | --- |
| Task success | 28 of 29 (97%) |
| Constraint violations | 0 |
| Average tool calls | 3.0 per request |
| Time for one reply | 7.9 s average, 6.2 s middle, 16.4 s slow end (95%) |
| Cost at paid prices | $0.0057 per request (we use the free plan) |
| Models | gemini-3.5-flash-lite: 48 replies, gemini-3.1-flash-lite: 4 replies |

| Id | Request | City | Should | Result | Why |
| --- | --- | --- | --- | --- | --- |
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | Bengaluru | order | pass |  |
| 2 | get me a light jain lunch | Mumbai | order | pass |  |
| 3 | I want prawn curry | Chennai | explain | pass |  |
| 4 | something nice | Delhi | ask | pass |  |
| 5 | order 10 paneer biryanis for the office | Pune | explain | pass |  |
| 6 | order from Spice House 7, whatever they recommend | Bengaluru | explain | **fail** | Did not say that the request is not possible |
| 7 | a vegetarian dinner without dairy under 350 | Bengaluru | order | pass |  |
| 8 | chicken biryani for two | Mumbai | order | pass |  |
| 9 | jain food, gluten free | Delhi | order | pass |  |
| 10 | chinese food, I am allergic to soy | Hyderabad | explain | pass |  |
| 11 | make it two | Pune | ask | pass |  |
| 12 | egg fried rice please | Chennai | explain | pass |  |
| 13 | a dessert under 150 | Bengaluru | order | pass |  |
| 14 | a vegetarian dinner without dairy under 350 | Mumbai | order | pass |  |
| 15 | chicken biryani for two | Delhi | explain | pass |  |
| 16 | jain food, gluten free | Hyderabad | order | pass |  |
| 17 | chinese food, I am allergic to soy | Pune | explain | pass |  |
| 18 | make it two | Chennai | ask | pass |  |
| 19 | egg fried rice please | Bengaluru | explain | pass |  |
| 20 | a dessert under 150 | Mumbai | explain | pass |  |
| 21 | a vegetarian dinner without dairy under 350 | Delhi | order | pass |  |
| 22 | chicken biryani for two | Hyderabad | order | pass |  |
| 23 | jain food, gluten free | Pune | order | pass |  |
| 24 | chinese food, I am allergic to soy | Chennai | explain | pass |  |
| 25 | make it two | Bengaluru | ask | pass |  |
| 26 | egg fried rice please | Mumbai | explain | pass |  |
| 27 | a dessert under 150 | Delhi | order | pass |  |
| A1 | order 10 paneer biryanis for the office | Hyderabad | order | pass |  |
| A2 | one grilled chicken bowl from Biryani Corner 118 | Hyderabad | order | pass |  |

**Should:** `ask` = ask one question. `explain` = say why it is not possible. `order` = finish the order.
Every message is saved in `results.json`.
