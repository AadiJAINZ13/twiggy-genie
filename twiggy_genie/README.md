# Step 7: Genie conversation prototype
From the project root, with Steps 2 through 6 installed and v1 seeded, run
    python -m twiggy_genie --check
    python -m twiggy_genie

No additional pip dependencies. Exit with exit. The standalone process launches
its own loopback Step 6 instance on a random port, with a temporary demo user.
It reads the seeded menu. It never uses the account DB on port 8004. The temporary
cart, orders and credentials disappear on exit. Do not import the CLI into production.
The client uses MCP for all commerce operations. Traces show real tool names.

Try each line separately:
    spicy veg under 300 within 30 minutes no peanuts
    add 1
    cart
    preview
    confirm
    status

Alternatively: veg dosa -> add 1 -> make it two -> preview -> cancel -> clear.
The planner receives only search text. Item selection and edits are handled locally.
An exact confirmation is accepted only after preview. A non-confirmation invalidates
the local quote. Above INR 2000 a second explicit confirmation is needed.
The last order ID is used for status. Read the filter summary before selecting.

Optional external planner: set GENIE_CHAT_URL (full trusted HTTPS chat completions
endpoint), GENIE_MODEL, GENIE_API_KEY in your private root .env, then run
    python -m twiggy_genie --llm
Only use a provider you trust that supports JSON object responses and the
messages/choices chat format. Search messages leave your device in this mode;
charges may apply. Never put credentials into prompts, Git, or screenshots.
Live model inference is unverified. --check uses mocked provider responses.

Limits: one item type per cart, fixed simulated Bengaluru location, veg and
peanut exclusion. Rules mode recognizes a limited English/Hinglish vocabulary.
It can miss constraints or negation. No allergy or real-delivery guarantees.
Search refinements require restating the full request. Only typed commands
mutate the cart. The agent confirmation policy is local; external MCP clients
can still call Step 6 directly. No browser UI, public hosting, full organizer
intent evaluation or claim of hidden-test accuracy. This is a development demo.
