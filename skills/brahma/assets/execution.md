# Private execution record

Read this when planning resource-consuming work, dispatching a packet or Workflow, resuming, or
recording independent acceptance. The sidecar belongs under this repository's git-excluded
`.claude/specs/` or `.claude/reviews/`. Keep the Markdown spec, plan and progress as the human
record. Team export is disabled.

## Start and dispatch

- Use this dispatch/settle procedure for the first call and every retry in every mode.
  Before dispatch, record the mode and entrypoint, exact workspace and approved inputs,
  assignment purpose, prerequisite task IDs and the next observation needed on resume.
  Reserve all nested calls inside the host-enforceable envelope or leave that operation unavailable.
- Record approved requirements and plan byte identities, trusted policy source and version,
  and captured input ID. Record approved limits or expressly uncapped values for tokens,
  microdollars and seconds, plus per-call ceilings, concurrency, retry allowances and completion
  reserve. An unknown or unavailable limit is a blocker when a ceiling is required.
- Invoke `python -I <skill>/scripts/run_state.py <operation> --repo <repo> --state <run>/state.json
  --payload <private-json>`. After `init`, include the latest `--revision` on mutations. Use
  `status` to reread. The init payload has `contract`, `authority`, `input_id`, `limits`,
  `per_call`, `reserve`, `concurrency`, and `retry_limits` by purpose. Each resource object
  has `tokens`, `microdollars`, and `seconds`. Use null only for explicit uncapped limits.
  Supply `entry: {mode, invocation, workspace, branch, requirements, plan}`. Use `HEAD`
  for detached checkout and omit the requirements or plan only before its approval.
  Approved entries carry `{path, sha256}`. Use `resume` to verify the selected workspace,
  checkout and contract and read the recorded outstanding attempts.
- Register each `task` with `task_id`, requirement IDs, check IDs, dependency task IDs, exact
  relative file paths and reserved decision IDs. Record an answered reserved choice with
  `decision`, the task and decision IDs, the exact answer, and current authority. Use `ready`
  to check prerequisites. Proceed on independent tasks while the affected task is blocked.
- Before actually starting a tool call, use `dispatch` with `task_id`, `kind`, current
  `authority` and `input_id`, `allowance`, and `enforceable`. Supply the real caps the host
  will apply in `enforceable`; use null where the tool cannot enforce one. Any capped dimension
  lacking enforcement prevents dispatch. A model estimate or prompt is not a host cap.
  A write packet uses `implement`. A judge or other independent evidence assignment uses
  a review-specific `observe` task or `verify` for delivery acceptance. Use `observe` for
  scouts, critics, step reviews, research, normal review Workflows and independent diff checks.
  Register separate observation tasks per dispatch, with a `resume_action` naming the expected
  host result or recovery evidence. If the exact expected file hashes are available, record them before writing in
  `expected_effect`; null as a file hash means deletion.
- Use one writer by default. Parallel writers require disjoint exact paths, accepted
  prerequisites, host isolation and separate integration evidence under the shared allowance.
  Decline an agent workaround for an Edit or Write denial.
- For a research, scout, critic or other observation call, `observe-open` does `task`, `ready`
  and `dispatch` in one transaction for a new task: give a new `task_id`, `requirements`, `checks`, current `authority`
  and `input_id`, `allowance`, `enforceable` and `resume_action`; it returns the attempt ID.
- After the tool returns call `settle` with `attempt_id`, the actual `usage`, and
  `outcome` (`produced`, `failed`, `unavailable`, or `cancelled`). Use null for usage
  the host did not report. Account for late results without accepting them. A settle with the
  wrong usage can be corrected with `amend-usage` (`attempt_id`, `usage`) until the next dispatch;
  the record keeps what it replaced. The host's token count for an agent that was continued with a
  message is cumulative across its turns: settle each dispatch with the difference from the agent's
  previous report. Workflow count
  bounds apply to discovery and verification dispatches; recording host-reported amounts
  does not establish enforceable token, spending or elapsed limits.

## Refused model

- A provider refusal is an agent that ends on an API error about access to its model (typically
  "Agent terminated early due to an API error" followed by HTTP 403, `PERMISSION_DENIED`, a model not
  found or not enabled, or "Your model provider refused the request"). It comes from Vertex AI or
  Bedrock projects that have not enabled that model. Rate limits, overload and timeouts are not
  refusals; they follow the normal retry allowance.
- Settle the attempt `unavailable`, then dispatch the same assignment once with no `model`: the
  session's model, which is running this skill and so is available. It counts against the retry
  allowance for its purpose.
- For the rest of the run, dispatch every role on the refused model straight to the session's model.
  Where two roles should differ (the second opinion), say when both now run on the session's model.
- Tell the user once per refused model, in your next message: the model, the provider's message in
  one line, and the roles that ran on the session's model instead. Note it in the run's output. The
  lasting fix is the README's note on Vertex AI and Bedrock.
- If the session's model is refused too, stop new dispatches and report it.

## Verification and recovery

- For Workflow continuation, use `checkpoint` with the settled attempt ID and the private
  result file path. Use `check-checkpoint` with that ID before passing continuation data
  back to the host. Each resumed dispatch uses the same authority and captured inputs.

- Keep the research, plan or review work on the pinned input. When the build produces a new
  approved target, record that input identity and only invalidate tasks depending on changed bytes.
  Do not reuse verdicts for a changed contract or target. Verify against the manifest's input ID,
  exact checks and independent evidence before using `accept`.
- For delivered build acceptance, use the captured requirements SHA-256 as `contract` and
  the captured authority SHA-256 as `authority`. Reserve the verify attempt with
  `verification: {manifest, runner, verdict}`. These paths point to the approved input
  manifest and two new private output files. The runner and pinned Workflow both carry the
  reserved attempt ID. The originating tool events are the host provenance for those files.
  Settle the attempt after both files exist so their bytes are retained in the ledger.
- `accept` takes `task_id`, completed independent `attempt_id`, `input_id`, and `authority`.
  It reads the sealed mechanical and judgment records, checks the live delivery target,
  and requires a decision for every unrequested change. An explicit user keep decision uses
  `scope` with the task, attempt and authority, the zero-based `item` in the saved verdict,
  and `decision: "keep"`. Removing an item changes the target and requires fresh verification.
- On resume, reread current grants and inputs. Use `invalidate` with affected task IDs,
  a new `input_id` and current `authority` on input or rule changes. Running or dependent
  obsolete results cannot accept. Use `recover` only for an interrupted writer that has stopped.
  It compares actual bytes to starting and expected hashes; matching effects need verification,
  ambiguous bytes block and are preserved. Check ownership and account for the original attempt
  before another dispatch.
- If two repair attempts leave the same unresolved failure, record hypotheses, supporting and
  contrary evidence and the next discriminating check. A diagnosis task stays read-only.
- On cancellation, call `cancel`, request host cancellation if available, preserve results and
  account for late usage separately. At resource exhaustion stop new dispatches and report the
  outstanding acceptance criteria as incomplete.
