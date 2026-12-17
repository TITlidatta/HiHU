# M3 plan: Services and local API

**Risks**
- A script or a model asks for `../accountant/pan.txt` (or a junction or absolute path) and gets it.
- Error messages reveal which folders exist outside the workspace (an existence oracle).
- A web page in the browser calls `http://127.0.0.1:8765` (DNS rebinding) or someone on café wifi reaches the API.
- A network blip makes a script retry `POST /tasks`, creating the task twice.
- A stale browser tab overwrites a newer edit.
- Recurring events drift by an hour after a DST change, or a flight landing after midnight appears on the wrong day.
- A webhook fires for a change that was then rolled back, or sends data off the machine.
- v1 clients break the day v2 ships.

**Assumptions**
- One user, one token; clients are local scripts, the CLI, and a future desktop UI.
- Personal-scale calendars (hundreds of series), so expansion on read is cheap enough.

**Decisions (see ASSUMPTIONS_AND_DECISIONS.md AD-20 to AD-27)**
- Workspaces are addressed as `(workspace name, relative path)`, never by absolute path.
- Every denial returns one generic message; the reason goes to observability only.
- Idempotency is enforced twice: by response replay in middleware, and by a dedup key on the service write itself.
- ETag/If-Match are required for updates (428 without them).
- Hooks use a transactional outbox, accept loopback targets only, and are HMAC-signed.
- Recurrence is expanded in the event's own zone.

**Done when**
- The boundary suite passes against the real neighbour folders (`workspace-old`, `accountant`, `journal`, a junction).
- Hostile paths are refused identically whether the target exists or not.
- API tests show 401/403/413/422/428/409/429 with the documented error shape, and the token never appears in any response.
- A retried POST produces one task, even when the stored response is lost.
- A London weekly meeting moves in IST after the UK clock change; a DST-gap occurrence is shifted and flagged.
- The partner ICS imports idempotently, and the malformed event is reported, not fatal.
- v1 and v2 serve the same data, and deprecation headers appear when configured.
