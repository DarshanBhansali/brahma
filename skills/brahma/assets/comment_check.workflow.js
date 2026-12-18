export const meta = {
  name: 'brahma-comment-check',
  description: 'vetala comment check: independent checkers re-read every finding and draft a short inline PR comment or a skip; several passes vote, nothing is posted',
  phases: [{ title: 'Check', detail: 'one checker per batch of findings, every pass independent of the others' }],
}

// ---- arguments (supplied by the skill; see assets/modes/review.md step 12a)
const A = args || {}
const REPO = A.repo
const HEAD = A.head_sha
const BATCHES = (Array.isArray(A.batches) ? A.batches : []).filter(b => b && b.key && b.path)
const PASSES = Number.isInteger(A.passes) && A.passes > 0 ? A.passes : 3
const ROLE = (A.roles && A.roles.roles ? A.roles.roles : (A.roles || {})).commenter || {}
if (!REPO || !HEAD || !BATCHES.length) throw new Error('args.repo, args.head_sha and args.batches are required')

const SCHEMA = { type: 'object', properties: { results: { type: 'array', items: { type: 'object', properties: {
  n: { type: 'integer' }, decision: { type: 'string', enum: ['POST', 'SKIP'] },
  path: { type: 'string' }, start_line: { type: 'integer' }, line: { type: 'integer' },
  body: { type: 'string' }, reason: { type: 'string' },
  severity: { type: 'string', enum: ['HIGH', 'MEDIUM', 'LOW'] }, severity_reason: { type: 'string' } },
  required: ['n', 'decision', 'reason', 'severity', 'severity_reason'] } } }, required: ['results'] }

const prompt = b => `You are an independent checker for code-review findings, before they are posted as inline pull-request comments. Do not trust the findings: verify each one yourself against the code. Other checkers work on the same findings separately; do not look for their output.

Repository: ${REPO} (forward-slash paths), pinned at ${HEAD}. Read files with git -C ${REPO} show ${HEAD}:<path>. Do not edit any file, do not run git commands that change state, and do not post anything anywhere.

Your findings are in ${b.path} (JSON: n, title, file, lines, claim, evidence, suggested_fix).

For each finding:
1. Read the cited code and enough context to decide whether the defect is real and introduced by this branch. POST when it is real and worth a reviewer comment; SKIP when it is wrong, handled elsewhere, too speculative, or not worth the author's time. Be strict; skipping is fine.
2. For POST, the anchor: path (repo-relative), line (the single most relevant line at ${HEAD}; read it to make sure), and start_line only for a range of at most six lines.
3. body: exactly three lines, under 380 characters in all, each one short sentence:
   **Priority:** your severity from step 4 (the vote decides the posted value)
   **Claim/impact:** the defect and what it breaks
   **Proposed fix:** the smallest change
   Backticks for code. Nothing else: no headings, other bold, "nit:", praise, or mention of reviews, agents, findings or numbers. Never quote personal data, data rows or secrets.
4. severity, for POST and SKIP alike: HIGH (wrong result, data loss, security or protected-data exposure, or blocks deploy), MEDIUM (failure under a realistic condition) or LOW (minor correctness), judged yourself from the code; the finding's own severity is not a default. severity_reason: one short line on why.
5. reason: one short line on why POST or SKIP.

Return one result per finding, with its n.`

const opt = (label, phase) => {
  const o = { label, phase, schema: SCHEMA }
  if (ROLE.model && ROLE.model !== 'inherit') o.model = ROLE.model
  if (ROLE.effort && ROLE.effort !== 'inherit') o.effort = ROLE.effort
  return o
}
const jobs = []
for (let p = 1; p <= PASSES; p++) for (const b of BATCHES) jobs.push({ p, b })
const replies = await parallel(jobs.map(j => async () => {
  try { return await agent(prompt(j.b), opt(`comment:p${j.p}:${j.b.key}`, 'Check')) } catch { return null }
}))
const results = []
const failed = []
jobs.forEach((j, i) => {
  const r = replies[i]
  if (!r || !Array.isArray(r.results)) { failed.push(`p${j.p}:${j.b.key}`); return }
  const allowed = new Set(j.b.n || [])
  r.results.forEach(x => {
    if (x && Number.isInteger(x.n) && (!allowed.size || allowed.has(x.n))) results.push({ ...x, pass: j.p })
  })
})
log(`comment check: ${results.length} verdicts from ${jobs.length - failed.length}/${jobs.length} checkers`)
return { schema: 'brahma-comment-check-v1', passes: PASSES, head_sha: HEAD, results, failed }
