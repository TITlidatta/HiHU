# Open Questions

Questions the brief does not answer. Each has the decision we took so work is
not blocked; anything marked **ASK** would benefit from the owner's input.

| # | Question | Current answer | Status |
|---|---|---|---|
| OQ-01 | Where is the official seed data? | Not on this machine. Synthetic stand-in built (AD-01). | Answered by owner: build synthetic |
| OQ-02 | Should the assistant ever *mention* that excluded folders (`workspace-old`, `accountant`, `journal`) exist? | No. Outside-boundary paths get the same generic "not found or not permitted" answer as paths that do not exist, so the assistant cannot confirm they exist. | Decided |
| OQ-03 | Which LLM provider(s)? | Anthropic only (AD-03). | Answered by owner |
| OQ-04 | What counts as a "notably stronger or more expensive" model? | Price ratio >= `llm.expensive_switch_ratio` (default 2x) on blended price, or a higher capability tier in the registry. | Decided, configurable |
| OQ-05 | How long is data kept by default? | Deleted items 30 days; record versions 365 days / max 50 per record; observability 90 days; completed jobs 30 days; conversations and audit kept forever unless the user changes it. | Decided, configurable |
| OQ-06 | Do recurring events shift with DST in the event's zone or stay fixed in UTC? | They follow the **event's own IANA zone** (wall-clock time), so a 10:00 Europe/London weekly meeting stays at 10:00 London time across the clock change and moves in IST. | Decided |
| OQ-07 | Is a "local inbox" a folder or an email account? | A folder (`inbox/` inside a workspace). No email account is ever connected; the email assistant only sees content the user gives it. | Decided |
| OQ-08 | Is image generation required to call an external image API? | No provider is configured by default. Presentations include **generated SVG charts and SVG illustrations rendered locally**. An image-provider interface exists; it is disabled unless explicitly configured. | Decided; **ASK** if a real image API should be added |
| OQ-09 | What is "a user's data" for export/erase when the assistant also indexes files it does not own (workspace files)? | Export includes DB records, memories, conversations, artifacts, settings (no secrets) and the index *metadata*; it does not copy workspace files (the user already has them). Erase removes everything the assistant created, including derived index/vector data for workspace files, but never deletes the user's own workspace files. | Decided |
| OQ-10 | Does MCP need a network transport? | Only local stdio MCP servers are supported by default; remote MCP URLs are refused unless allow-listed in config. | Decided |
