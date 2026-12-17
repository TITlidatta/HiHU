# Milestone status

**Status meanings**
- **IMPLEMENTED**: the code exists.
- **TESTED**: automated tests for it pass.
- **VERIFIED**: tests pass, *and* it was exercised end to end outside the test harness (real data dir, real server process or CLI), *and* ruff and mypy are clean.

Code existing is never enough for VERIFIED.

Last full run: 2026-12-16 (M9). **604 passed**, 0 failed, 1 skipped (the opt-in `live` LLM test, which needs a real key). After the run, the supervisor gained a model-readiness check and one test for it; `tests/agents/test_supervisor.py` was re-run: 10 passed. `ruff check` is clean on `src` and `tests`, and `mypy src` is clean (146 files). `mypy` on the new M9 test files is clean; older test files still have the notes listed at M8.

| Milestone | Status | Evidence | Known gaps |
|---|---|---|---|
| M1 Foundation | VERIFIED | `tests/unit/test_config.py`, `test_observability.py`, `test_cli.py`; `lda config validate/show/defaults` run against a fresh data dir | Coverage report not yet produced (M10) |
| M2 Data layer | VERIFIED | `tests/integration/test_data_layer.py`, `test_merge.py`; migration up/down/up run on a real file; `lda db current` | Version pruning scale not load-tested |
| M3 Services + API | VERIFIED | `tests/api/test_api.py`, `tests/security/test_workspace_boundary.py`, `test_recurrence.py`; `lda serve` started, then health (public), 401 without token, and an authenticated create checked with curl | v2 covers tasks only; resumable uploads are in M4 |
| M4 Jobs, scheduling, streaming | VERIFIED | `tests/jobs/` (58 tests), `test_cli.py` lock/worker tests; `lda serve` on a fresh data dir: live `/v1/feed/stream` showed a task change and a reminder firing on time, a second server was refused, and a job stream with `cancel_job_on_disconnect` cancelled its job | No LLM streaming yet (M5 plugs into the same SSE/cancel); worker is single-process by design |
| M5 LLM gateway + agents | VERIFIED | `tests/agents/` (gateway 34, agents 24, API 8, live 1 opt-in), `tests/security/test_pii.py` (13); migration 0004 up/down/up on a real file; `lda serve` with no key: chat → 503 `missing_api_key` with guidance, `/v1/llm/status` not ready, profile/memories/approvals work; logs and observability scanned: no private text, no token | No real-model call was made: model behaviour is verified with scripted replies only, and the live test is opt-in. PII detection does not cover names or addresses. The approval rule is risk-based until M8 policies. No file tools for agents yet (M6) |
| M6 Knowledge / RAG | VERIFIED | `tests/knowledge/` (90 tests: extraction 27, indexing 20, retrieval 17, agents + tables 16, API + eval 9, CLI 1); migration 0005 up/down/up on a real file, with FTS triggers checked on insert, update and delete; `lda serve` on a fresh data dir: seed corpus indexed by a queued job (18 indexed, 2 skipped for sensitivity), hybrid search with conflicts, a probe for restricted content returned nothing, chat without a key gave 503, retrieval eval hit@5 1.00, MRR 0.96, leaks 0; logs, observability and the database scanned: no restricted content, no token | Default embedder is lexical (no cross-language synonyms; romanised-Hindi questions only reach `weak`). Contradictions are detected only in `Key: value` and key-number facts. No OCR program ships (OCR is tested with a fake command). Sensitivity comes from rules and markers only (PII-based classification in M8). Knowledge assistants were exercised with scripted model replies only; no real-model run |
| M7 LangGraph assistants | VERIFIED (with a scripted model) | `tests/graphs/` (67 test functions, 75 cases: runtime 18, meeting 12, email 10, presentation 9, memory 12, API 5, CLI 1); migration 0006 up/down/up on a real data dir, checkpoint tables included; real `lda serve` without a key: meeting run fails `permanent` with a message naming ANTHROPIC_API_KEY, path traversal refused, no send route (404), 401 without token; real HTTP server + worker with the scripted model: meeting → waiting → approve → completed (second resume 409, reprocess = `load, finish`, 5 commitments, 21 checkpoints), presentation download with CSP and no script, email draft with a bank account → reject → masked, not sent; `lda graphs list/runs` on a real data dir; logs, observability and crash reports scanned: no key, no transcript text | **No real-model run**: every graph is verified with scripted replies only. Owner/deadline rules are English-centric. Image provider is `command` only (tested with a fake command). Memory extraction quality depends on the model and is untested live |
| M8 Safety, control and trust | VERIFIED (with a scripted model) | `tests/safety/` (60: policy 24, agent integration 5, monitor + audit 11, data rights 11, API + CLI 9), `tests/graphs/test_safety_graphs.py` (7); migration 0007 up/down/up on a real data dir; real `lda serve`: never-send and path escape refused, preview without change, export job + download (no `.env`), erasure verified and dropped the older export containing the item, 12 bad logins → `access_denied` alert, audit verify ok, 401 without token; byte scan of the data dir: no erased text, no token | Injection detection is pattern-based. Person names are pseudonymised only when known. Audit anchors share the data dir. Security counters are in memory between flushes. **No real-model run.** See [SECURITY_REVIEW.md](SECURITY_REVIEW.md) |
| M9 Multi-agent coordination, workflows | VERIFIED (with a scripted model) | 117 test cases: `tests/workflows/` (expressions 36, definitions 19, engine 20, triggers 8, plugins + MCP 11, drafts + API + CLI 6), `tests/agents/test_custom_assistants.py` (7), `tests/agents/test_supervisor.py` (10); migration 0008 up/down/up on a real data dir; real `lda serve`: trusted plugin and a real stdio MCP server listed and used in a workflow, run refused before approval (409), simulation, approval interrupt with a second answer refused (409), rollback with `compensated` and `irreversible`, an event trigger through the real dispatcher, `/v1/ask` and `/v1/workflows/draft` 503 without a key, custom assistant created and routable, audit verified, no token in the data dir | **No real-model run**: routing, drafts and assistant steps use scripted replies. Plugins and MCP servers are process-isolated, not OS-sandboxed. Event triggers need the server running. Routing similarity is word overlap (no synonyms). README and requirements.lock referenced by pyproject are missing (pre-existing; M10) |
| M10 Evaluation, packaging | NOT STARTED | | CLI started early (`lda init/serve/worker/config/db/token`) |

## M3 feature detail

| Feature | Status | Test(s) |
|---|---|---|
| Workspace boundary (traversal, absolute, junction, ADS, reserved names) | VERIFIED | `test_service_refuses_escapes`, `test_symlink_escape_refused`, `test_absolute_path_of_neighbour_refused` |
| No existence oracle; neighbours hidden from listings | TESTED | `test_no_existence_oracle`, `test_listing_never_reveals_neighbours` |
| Boundary tightening takes effect immediately | TESTED | `test_tightening_boundary_takes_effect_immediately` |
| Token auth, Host check, rate limit, size limit | VERIFIED | `test_token_required`, `test_dns_rebinding_host_rejected`, `test_rate_limit_with_retry_after`, `test_request_size_limit` |
| Idempotency (replay, lost-response safety) | TESTED | `test_retried_request_is_not_executed_twice`, `test_idempotency_survives_lost_response` |
| ETag/If-Match, merge, 409 with current record | TESTED | `test_task_lifecycle_and_etags`, `test_stale_browser_tab_gets_409_with_current`, `test_notes_merge_and_restore` |
| Recurrence across DST, gaps, exceptions, flights, all-day | TESTED | `tests/unit/test_recurrence.py` |
| Clash detection | TESTED | `test_clashes_real_and_apparent`, `test_calendar_api` |
| ICS import (idempotent, malformed tolerated) | TESTED | `test_ics_import_partner_export_idempotent` |
| Hooks (outbox, loopback-only, signed, no hook on rollback) | TESTED | `test_hooks_loopback_only_and_signed_delivery`, `test_no_hook_for_rolled_back_change` |
| v1/v2 side by side, deprecation headers | TESTED | `test_v1_and_v2_side_by_side_with_deprecation` |
| Request observability (run id, spans, `/v1/runs/{id}`) | TESTED | `test_every_request_recorded_with_run_id` |
| Audit of API writes | TESTED | `test_audit_trail_for_api_writes` |

## M4 feature detail

| Feature | Status | Test(s) |
|---|---|---|
| Priority + run_at ordering; no double claim under concurrency | TESTED | `test_priority_then_run_at_order_and_future_jobs_wait`, `test_no_job_is_claimed_twice_under_concurrency` |
| Retries with jittered backoff, dead-letter, manual retry, permanent errors, timeouts | TESTED | `test_retry_with_backoff_then_dead_letter_then_manual_retry`, `test_permanent_error_goes_straight_to_dead_letter`, `test_timeout_counts_as_failed_attempt` |
| Lease expiry recovery + fencing of stale workers | TESTED | `test_expired_lease_is_recovered_and_stale_worker_is_fenced` |
| Crash recovery after a real process kill | VERIFIED | `test_process_killed_mid_job_is_finished_after_restart` (subprocess `os._exit`), integrity check ok |
| Cancel pending / running async / running sync jobs | VERIFIED | `test_cancel_*`; job cancelled on stream disconnect against a real server |
| Scheduler timing across DST, gaps, intervals, long outages | TESTED | `test_daily_time_stays_local_across_uk_clock_change`, `test_time_in_dst_gap_moves_forward`, `test_long_outage_on_hourly_schedule_is_cheap` |
| Missed-run policies, cap, pause/resume, crash-safe ticks | TESTED | `test_missed_runs_after_three_days_off[*]`, `test_run_late_is_capped`, `test_paused_time_is_not_missed`, `test_crash_between_enqueue_and_advance_never_doubles` |
| Reminders (late after sleep), daily briefing coalesced, built-in schedules follow settings | VERIFIED | `test_reminder_fires_once_and_is_marked_late_after_sleep`, `test_daily_briefing_after_weekend_off_runs_once`, `test_builtin_schedules_follow_settings`; reminder seen firing on a real server |
| Work limiter (separate pools, FIFO, hot limits, cross-thread, no leak on cancel) | TESTED | `tests/jobs/test_limiter.py` |
| SSE: order, resume, cancel by id, disconnect, keepalive, safe errors | VERIFIED | `tests/jobs/test_streaming_feed_cache.py`; live feed via curl |
| Unified feed (no rolled-back changes, ids only), feed retention | TESTED | `test_entity_changes_on_feed_but_not_rolled_back_ones`, `test_feed_retention` |
| Resumable uploads (resume, crash between write and commit, checksum, boundary, expiry) | TESTED | `tests/jobs/test_uploads.py` |
| Cache (TTL, hashed keys, invalidation) | TESTED | `test_cache_ttl_invalidate_and_hashed_keys` |
| One server per data dir | TESTED | `test_only_one_server_per_data_dir`; refused second `lda serve` |

## M5 feature detail

| Feature | Status | Test(s) |
|---|---|---|
| Single gateway; SDK retries off; request shape (cache_control, effort, strict tools; no thinking/temperature/tool_choice) | TESTED | `test_anthropic_provider_request_shape` |
| Retry with backoff and Retry-After; fallback order; not_found skips; auth/bad_request stop; exhaustion lists attempts | TESTED | `test_retry_*`, `test_fallback_after_retries_used_up`, `test_not_found_*`, `test_auth_error_*`, `test_bad_request_*`, `test_all_fallbacks_exhausted_lists_attempts` |
| Expensive fallback needs permission | TESTED | `test_more_expensive_fallback_needs_permission` |
| Missing key: clear error, nothing sent or stored | VERIFIED | `test_missing_key_*` (gateway, agent, API); real server returned 503 with guidance |
| Monthly budget | TESTED | `test_budget_exceeded_blocks_calls` |
| Usage and cost (cache, long-prompt tier, overrides, server-side fallback model billed) | TESTED | `test_success_records_usage_*`, `test_cost_includes_*`, `test_server_side_fallback_model_*`, `/v1/llm/usage` API test |
| No prompt/reply text in usage, observability or logs | VERIFIED | `test_no_prompt_or_reply_text_in_observability_or_logs`; real server data dir scanned |
| Refusals and server-side refusal fallback flag | TESTED | `test_refusal_*`, `test_server_refusal_fallback_flag`, agent `test_refusal_and_max_tokens` |
| PII pseudonymization round trip (text, tool inputs, tool results), secrets one-way | TESTED | `tests/security/test_pii.py`, `test_pii_*` (gateway and agent) |
| Preserved thinking: assistant turns sent back unchanged within a run | TESTED | `test_assistant_turns_sent_back_unchanged_*`, `test_task_agent_creates_task_with_subtasks` |
| Streaming with restore, cancel (partial kept), reset after a mid-stream failure; SSE chat endpoint | TESTED | `test_stream_*`, `test_streaming_events`, `test_cancel_keeps_partial_reply`, `test_chat_stream_sse` |
| SDK error normalisation | TESTED | `test_sdk_errors_are_normalized[*]` |
| Agent loop: validation errors and unknown tools fed back, max steps, text-only persistence | TESTED | `test_invalid_arguments_*`, `test_unknown_tool_*`, `test_max_steps_*`, `test_conversation_persists_text_only` |
| Write modes and approvals (auto/propose/apply, idempotent apply, reject, expiry) | TESTED | `test_high_risk_change_*`, `test_propose_mode_*`, `test_apply_mode_*`, `test_rejected_and_expired_*`, `test_approvals_api` |
| Task agent (subtasks, update with versions, complete, prioritise) | TESTED | `test_task_agent_creates_task_with_subtasks`, `test_update_and_complete_task_with_versions` |
| Calendar agent (free slots with preferences, profile default length, occurrence move/cancel) | TESTED | `test_free_slots_*`, `test_calendar_agent_creates_event_*` |
| Personalized agent (memory provenance, supersession, forget approval, profile validation) | TESTED | `test_remember_with_provenance_and_contradiction`, `test_forget_needs_approval_by_default`, `test_update_profile_tool_and_validation`, `test_profile_and_memories_api` |
| General agent is read-only; all tool schemas strict and self-contained | TESTED | `test_general_agent_is_read_only`, `test_tool_schemas_are_strict_and_self_contained` |
| Long-conversation summary job | TESTED | `test_long_conversation_is_summarized_in_background` |
| Tests never reach a real model | TESTED | autouse guard in `tests/conftest.py`, `test_real_provider_is_blocked_in_tests` |
| Live model smoke test | NOT RUN | `tests/agents/test_live.py` (opt-in, needs `LDA_LIVE_ANTHROPIC_API_KEY`) |

## M6 feature detail

| Feature | Status | Test(s) |
|---|---|---|
| Formats: PDF, DOCX, TXT, Markdown, CSV, XLSX, JSON, HTML; content-based type detection; encodings | VERIFIED | `test_seed_corpus_statuses[*]`, `test_generated_docx_xlsx_json`, `test_text_encodings`, `test_extension_mismatch_*`; live index of the seed corpus |
| Local OCR through a configurable command (scanned PDF pages, images); missing program and failures are warnings | TESTED | `test_ocr_*` (fake OCR script), `test_ocr_job_indexes_scanned_pdf` |
| Folder selection, recursive / non-recursive, include globs | TESTED | `test_include_globs_and_non_recursive`, API `test_source_index_search_flow` |
| Metadata extraction (title, author, front matter, tables with notes) and locators | TESTED | `test_pdf_pages_and_docx_headings_keep_locators`, `test_markdown_front_matter_*`, `test_csv_keeps_original_row_numbers_*` |
| Chunking with overlap; locators preserved | TESTED | `test_chunking_respects_size_and_overlap` |
| Local embeddings, persistent vectors in SQLite | VERIFIED | `test_embedder_change_reembeds`; live server |
| Incremental indexing and file-change detection (stat, hash, missing, hidden); scheduled re-scan | TESTED | `test_second_pass_reads_nothing`, `test_changed_file_is_reindexed`, `test_touched_but_identical_*`, `test_deleted_and_newly_hidden_*`, `test_index_job_and_rescan_schedule` |
| Exact and near duplicate detection; orphan promotion; collapsed in results | TESTED | `test_exact_and_near_duplicates`, `test_orphan_duplicate_is_promoted`, `test_duplicates_collapse_and_per_document_cap` |
| Crash recovery and interrupted runs | TESTED | `test_crash_mid_run_leaves_consistent_state_*`, `test_running_run_left_by_a_crash_*` |
| Index rebuild (all / one workspace) and source removal | TESTED | `test_rebuild_and_remove_source`, `test_reindex_rescan_rebuild_jobs` |
| Sensitivity: rules, markers (raise only), skip without storing content, cap per request / workspace / model, rule tightening without re-index | VERIFIED | `test_restricted_documents_store_no_content`, `test_new_file_with_marker_*`, `test_sensitivity_cap_*`, `test_tightening_a_rule_*`, `test_lower_workspace_max_*`; live database scan |
| Workspace boundary: neighbours, hidden files, unknown workspaces, traversal, deleted files | VERIFIED | `test_hidden_files_and_neighbours_never_indexed`, `test_workspace_filters`, `test_restricted_and_neighbouring_documents_cannot_be_read`, `test_search_permission_errors_are_generic`; live restricted probe |
| Hybrid retrieval: keyword, semantic, RRF fusion, re-rank, explain | VERIFIED | `test_hybrid_fusion_uses_both_signals`, `test_basic_answers_rank_first`, `test_keyword_query_is_safe_and_stemmed`; eval on live server |
| Accents, CJK, mixed Hindi-English | TESTED | `test_accents_and_scripts`, `test_unicode_names_and_scripts`, eval categories `accents`, `multilingual` |
| Context construction: numbered sources, untrusted-data preamble, escaping, budget | TESTED | `test_context_blocks_are_escaped_numbered_and_bounded`, `test_injection_passages_are_flagged` |
| Prompt injection in retrieved material: hidden HTML removed, instructions flagged, never acted on | TESTED | `test_html_hidden_text_is_removed`, `test_planted_instruction_*`, `test_injected_instruction_reaches_model_only_as_flagged_data` |
| Document Q&A, research and tabular assistants | TESTED | `tests/knowledge/test_knowledge_agents.py` (scripted model) |
| Citations required (resolved, invalid removed, uncited listed) | TESTED | `test_cited_answer_resolves_sources`, `test_invented_citation_is_removed`, `test_uncited_answer_gets_sources_listed`, `test_assistant_endpoint_returns_citations` |
| Contradictions detected and surfaced | TESTED | `test_conflicts_between_documents`, `test_no_false_conflict_*`, `test_research_agent_compares_documents`, `test_cited_answer_resolves_sources` |
| Insufficient evidence stated instead of invented answers | TESTED | `test_unanswerable_questions_have_no_evidence`, `test_no_evidence_forces_an_honest_answer`, `test_model_saying_insufficient_*`, `test_answer_without_searching_is_marked` |
| Exact table queries with row-number citations; changed files refused | TESTED | `test_tabular_agent_queries_exactly`, `test_query_table_*`, `test_table_helpers` |
| Grounded QA evaluation dataset; metrics stored and compared over time | VERIFIED | `test_retrieval_evaluation_meets_targets_and_compares`, `test_compare_detects_regressions`, `test_custom_dataset_*`, `test_cli_index_search_status_eval`; live server run |
| CLI: `lda knowledge index/search/status`, `lda eval retrieval` | TESTED | `test_cli_index_search_status_eval` |
| Performance at personal scale | TESTED | `test_large_folder_is_reasonably_fast` (300 files), `test_search_is_fast_enough` (< 0.5 s per search) |
| Neural embedder (fastembed) | IMPLEMENTED | Optional; not installed, not tested |

## M7 feature detail

| Feature | Status | Test(s) / evidence |
|---|---|---|
| StateGraph runtime: run/thread ids, job execution, streaming to the feed, limits, cancel | VERIFIED | `test_catalogue_mermaid_and_tracing_off`, `test_send_fans_out_with_concurrency_limit`, `test_cancel_waiting_run`, `test_feed_events_carry_no_content`; live server |
| SQLite checkpointer in the app database, migrated with the app | VERIFIED | `test_checkpoints_live_in_the_app_database`; migration 0006 up/down/up on a real data dir |
| Interrupts and resume (`interrupt`, `Command(resume)`), survives restart; reject, partial approval with edits, timeout; no duplicate side effects | VERIFIED | `test_interrupt_survives_restart_and_resumes`, `test_resume_is_compare_and_set`, `test_reject_and_partial_approval_with_edits`, `test_interrupt_timeout_sweep`; live approve + 409 on second resume |
| `Command(update)`, `Command(goto)`, update+goto | TESTED | `test_auto_approve_routes_with_command_goto`, `test_no_duplicate_tasks_on_reprocess` (update+goto in `load`), branch tests |
| `Send` fan-out with concurrency limit, reducers, partial failure, bounded retry | TESTED | `test_send_fans_out_with_concurrency_limit`, `test_failed_workers_are_retried_then_reported`, `test_every_worker_failing_permanently_fails_the_run` |
| Temporary vs permanent errors; node RetryPolicy; retry from checkpoint keeps finished work; crash recovery | TESTED | `test_temporary_errors_use_node_retry_policy`, `test_failure_then_retry_from_checkpoint_keeps_finished_work`, `test_crash_recovery_continues_from_newest_checkpoint`; live missing-key failure |
| Replay, branch (time travel), compare, checkpoint inspection | TESTED | `test_replay_branch_and_compare`, `test_graph_catalogue_branch_compare_over_http` |
| Retention of runs and checkpoints | TESTED | `test_retention_purges_runs_and_checkpoints` |
| Meeting analyzer: parse, segment, extract, merge, owners, deadlines, ambiguities, history, trends, conflicts, tasks, memory | VERIFIED (scripted model) | `test_steerco_report_is_structured_and_traceable`, `test_beacon_series_history_trends_conflicts`, `test_owner_rules`, `test_deadlines_resolve_against_meeting_date[*]`, `test_parse_*`; live run |
| No duplicate tasks on reprocess; commitments tracked until done | VERIFIED (scripted model) | `test_no_duplicate_tasks_on_reprocess`, `test_commitments_tracked_until_done`, `test_unapproved_commitments_can_be_closed_by_hand`; live reprocess |
| Planted instructions in transcripts stay data; sensitivity ceiling for workspace files | TESTED | `test_planted_instructions_stay_data`, `test_workspace_file_input_and_sensitivity_ceiling` |
| Presentation creator: brand rules, template inheritance, charts from sourced numbers, self-contained HTML, review interrupt | VERIFIED (scripted model) | `test_branded_deck_is_self_contained_and_follows_the_rules`, `test_chart_only_from_numbers_in_the_sources`, `test_review_interrupt_reject_and_approve_with_edits`, `test_validator_and_svg_sanitizer`, `test_check_and_enforce_rules`; live download |
| Images via an explicitly configured provider only | TESTED | `test_image_provider_runs_only_when_configured` (fake command) |
| Public decks use public sources only; research via the knowledge index | TESTED | `test_public_deck_refuses_non_public_source`, `test_research_workers_use_the_knowledge_index` |
| Email assistant: drafts only, never sends; bounded critique loop; sensitive values need a decision; pseudonymised outbound | VERIFIED (scripted model) | `test_draft_is_saved_never_sent`, `test_no_sending_code_anywhere`, `test_critique_loop_is_bounded`, `test_sensitive_values_need_a_decision`, `test_outbound_text_is_pseudonymised`; live reject → masked, 404 on send |
| Long-term memory: provenance/why, merge, conflicts flagged not resolved, stale/expiry, correction, deletion, survives restart | TESTED | `tests/graphs/test_memory.py` (12), `test_memory_provenance_over_http` |
| CLI: `lda graphs list/runs/pending/show` | VERIFIED | `test_cli_graphs_inspection`; run on a real data dir |

## M8 feature detail

| Feature | Status | Test(s) / evidence |
|---|---|---|
| Policy engine: the 10 checks before every action, with decisions recorded | VERIFIED | `test_reads_allowed_and_not_audited`, `test_unidentified_actor_or_action_denied[*]`, `test_repeated_denials_raise_one_alert`; live `/v1/safety/evaluate` |
| Locked rules (never send; no self-editing of policy) | VERIFIED | `test_never_send_is_locked_even_against_user_rules_and_approval`, `test_assistants_cannot_edit_policy`; live |
| User rules file: globs, first match wins, fail closed, validation | TESTED | `test_user_rules_first_match_wins_with_globs`, `test_invalid_rules_file_fails_closed_then_recovers`, `test_missing_rules_file_fails_closed`, `test_parse_policy_rejects_bad_files[*]`, `test_cli_policy_audit_export_erase` |
| Workspace, sensitivity and spending checks in the policy | VERIFIED | `test_workspace_boundary_and_read_only`, `test_read_only_workspace_refuses_writes`, `test_sensitivity_ceiling_and_external_cap`, `test_monthly_budget_and_daily_limit`, `test_graph_start_refused_when_budget_used_up`; live path escape |
| Agents: deny, approval with preview, re-check on apply | TESTED | `test_user_rule_denies_tool_call`, `test_approval_carries_preview_and_apply_rechecks_policy` |
| Prompt-injection screening of tool results, transcripts, emails and documents, with run taint | TESTED (scripted model) | `test_injection_in_tool_result_taints_run`, `test_planted_instruction_forces_confirmation_even_with_auto_approve`, `test_injected_instruction_reaches_model_only_as_flagged_data` |
| Dry run: agents, meeting, email, presentation, single-call preview | VERIFIED | `test_dry_run_returns_preview_and_changes_nothing`, `test_meeting_dry_run_saves_nothing`, `test_email_dry_run_and_policy_interrupt`, `test_presentation_dry_run_writes_no_artifact`, `test_preview_route`; live preview |
| Graph policy gates with `interrupt()` and rule denies | TESTED | `test_email_dry_run_and_policy_interrupt`, `test_rule_blocks_meeting_tasks` |
| Audit trail: hash chain + anchors (edit, rewrite, truncation) | VERIFIED | `test_edited_entry_breaks_chain`, `test_consistent_rewrite_is_caught_by_anchor`, `test_truncated_tail_is_caught_by_anchor`, `test_anchor_written_once_per_head_and_when_due`; live `/v1/audit/verify`, `lda audit verify` |
| PII: consistent per-conversation pseudonyms, known names, nothing in logs or requests | TESTED | `test_pii_tokens_consistent_across_turns_and_never_sent` (found and fixed the leak of history turns), `tests/security/test_pii.py` |
| Alerts: spend, spike, file access, refused access + failed logins, policy violations; acknowledge | VERIFIED | `test_spend_alerts_daily_and_spike`, `test_unusual_file_access_but_not_for_indexing_jobs`, `test_refused_access_and_failed_logins_raise_alert`, `test_alert_ack_and_outbox_event`, `test_alert_routes`; live `access_denied` |
| Data export: all tables, artifacts, manifest with hashes, no secrets | VERIFIED | `test_export_has_everything_but_secrets`, `test_export_download_names_are_validated[*]`, `test_export_job_download_and_delete`; live |
| Verified erasure: versions, FTS, sub-items, vault, derived memories, checkpoints, backups, logs, exports, raw bytes, receipt | VERIFIED | `test_erase_task_everywhere_and_verify`, `test_erase_conversation_with_vault_and_derived_memory`, `test_erase_note_keeps_same_text_in_other_records_but_reports_it`, `test_erase_document_removes_chunks_and_optionally_file`, `test_erase_graph_run_removes_checkpoints`, `test_erase_meeting_with_its_tasks`, `test_erase_route_obeys_user_rules`; live erase + byte scan |
| Factory reset | TESTED | `test_erase_everything_keeps_config_and_env`, `test_cli_erase_all_needs_yes` |
| Security docs | IMPLEMENTED | `docs/SECURITY_REVIEW.md`, `docs/THREAT_MODEL.md`, `docs/DATA_PRIVACY.md` |

## M9 feature detail

| Feature | Status | Test(s) / evidence |
|---|---|---|
| Supervisor: router (explicit, learned, model), one entry point `/v1/ask`, persisted and checkpointed | VERIFIED (scripted model) | `test_routes_to_one_assistant_and_persists_the_run`, `test_explicit_mention_and_forced_choice_skip_the_model`; live `/v1/ask` (503 without key) |
| Multi-agent requests in parallel (`Send`, reducer, ordered reply) | TESTED | `test_independent_parts_run_in_parallel` |
| Ask for clarification; admit when nothing fits | TESTED | `test_asks_when_unsure_and_admits_no_fit`, `test_workflow_assistant_starts_a_background_run` (missing input) |
| Learn from routing corrections | TESTED | `test_learns_from_corrections`, `test_orchestration_over_http` |
| Handoffs in a subgraph (bounded); hierarchical team (workflow assistants as durable runs) | TESTED | `test_handoff_between_assistants`, `test_handoff_limit`, `test_workflow_assistant_starts_a_background_run` |
| Custom assistants: name, description, instructions, model, tools, workspaces, permissions, limits, budget; versioned; under M8 rules | VERIFIED | `tests/agents/test_custom_assistants.py` (7); live create, reserved name refused, routable |
| Custom tools (plugins): restricted folder, hash-pinned trust, scrubbed env, limits; same policy, approval and audit | VERIFIED | `test_plugin_needs_trust_and_runs_isolated`, `test_changed_plugin_is_untrusted_until_reviewed`, `test_plugin_limits[*]`, `test_plugin_tool_in_custom_assistant`; live plugin step |
| Local MCP integrations under the same checks | VERIFIED | `test_mcp_tools_listed_called_and_isolated`, `test_mcp_refuses_to_pass_secrets`, `test_mcp_workflow_action_goes_through_policy`; live MCP step |
| Workflow language: variables, conditions, loops, steps, sub-workflows, input/output mapping, error handling, retries, approvals, timeouts, compensation, versioning | VERIFIED | `test_definition.py` (19), `test_expressions.py` (36), `test_branches_loops_repeat_set_and_outputs`, `test_sub_workflow_inputs_outputs_and_approval_rule`, `test_retry_then_success`, `test_versions_approval_and_restore`; live |
| Natural-language creation: draft, validate (with repair), show steps and permissions, simulate, approval before first real run | TESTED (scripted model) | `test_draft_from_description_validates_and_needs_approval`, `test_draft_gets_one_repair_round`, `test_draft_that_stays_invalid_is_not_saved`, `test_dry_run_changes_nothing` |
| Triggers: time, file changes, inbox, calendar, task and app events, workflow completion; exactly once; loop guards | VERIFIED | `tests/workflows/test_triggers.py` (8); live event trigger through the dispatcher |
| Execution and rollback: every run persisted, completed steps tracked, compensation, honest irreversible reporting | VERIFIED | `test_failure_rolls_back_completed_steps_honestly`, `test_undo_denied_by_rules_is_reported_not_claimed`, `test_custom_compensation_and_on_failure_stop`, `test_retry_after_crash_does_not_duplicate`; live rollback |
| Approval steps: timeout, rejection, escalation, resume, cancellation, audit, on `interrupt()` with checkpoints | VERIFIED | `test_approval_approve_resumes`, `test_approval_reject_rolls_back`, `test_approval_timeout_rejects_and_escalation`, `test_cancel_waiting_run`; live approve and 409 |
| Policy on every workflow step (rules, approvals, taint, workspace boundary, dry run) | TESTED | `test_policy_rules_apply_to_workflow_steps`, `test_injection_in_read_content_taints_and_forces_approval`, `test_workspace_boundary_applies` |
| Docs | IMPLEMENTED | `docs/WORKFLOWS.md`, `docs/ORCHESTRATION.md`, AD-73 to AD-82, API, CONFIGURATION, DATA_MODEL, THREAT_MODEL (T13 to T16), SECURITY_REVIEW |
