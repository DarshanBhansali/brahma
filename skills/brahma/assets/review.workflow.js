export const meta = {
  name: 'brahma-review',
  description: 'vetala: one comprehensive pass per slice of the branch (every changed file in exactly one slice), findings merged by location and kept, then a grounding check that ranks each finding by its evidence; nothing is deleted by a vote',
  phases: [
    { title: 'Find', detail: 'one finder pass per slice, each with its slice files and their linked context' },
    { title: 'Merge', detail: 'one defect raised by several passes is kept once, with how many passes found it' },
    { title: 'Ground', detail: 'is the quoted evidence at the cited lines, in code this branch changed? (ranks, never deletes)' },
  ],
}

// ---- arguments (all supplied by the skill; see assets/modes/review.md)
const A = args || {}
const dispatchCounts = {}
const dispatchLimit = Number.isSafeInteger(A.dispatch_limit) && A.dispatch_limit >= 0 ? A.dispatch_limit : Infinity
let skippedDispatches = 0
const callAgent = async (prompt, options) => {
  if (Object.values(dispatchCounts).reduce((a, b) => a + b, 0) >= dispatchLimit) {
    skippedDispatches++
    return { dispatchSkipped: true }
  }
  const role = options.label.split(':')[0]
  dispatchCounts[role] = (dispatchCounts[role] || 0) + 1
  try {
    return await agent(prompt, options)
  } catch {
    log(`Assignment unavailable: ${options.label}`)
    return null
  }
}
const REPO = A.repo
const BASE = A.base
const BRANCH = A.branch
const HEAD_SHA = A.head_sha || ''
const SNAPSHOT = !!A.snapshot
const BASE_SHA = A.base_sha || ''
const REF = HEAD_SHA || BRANCH
const BASE_REF = BASE_SHA || BASE
const RANGE = A.range || (HEAD_SHA && BASE_SHA ? `${BASE_SHA}..${HEAD_SHA}` : `${BASE}...${BRANCH}`)
const PATH = A.path || ''
const INPUT_ID = A.input_id || HEAD_SHA
const CONTEXT = A.context || ''
const MECHANICAL = A.mechanical_path || ''
const DESIGN_DOCS = Array.isArray(A.design_docs) ? A.design_docs : []
const CANDIDATE_DOCS = Array.isArray(A.candidate_design_docs) ? A.candidate_design_docs : []
const RULE_FILES = (Array.isArray(A.rule_files) ? A.rule_files : []).filter(r => r && r.read && !r.missing)
const LIBRARIES = (Array.isArray(A.libraries) ? A.libraries : []).filter(l => l && l.name)
const ACK = (Array.isArray(A.acknowledged) ? A.acknowledged : []).filter(a => a && a.path && a.text)
const DECISIONS = (Array.isArray(A.decisions) ? A.decisions : []).filter(r => r && r.decision)
const SLICES = (Array.isArray(A.slices) ? A.slices : []).filter(s => s && s.key && Array.isArray(s.own) && s.own.length)
const CHECKLIST = (Array.isArray(A.dimensions) ? A.dimensions : []).filter(d => d && d.title)
const PASSES = Number.isInteger(A.passes) && A.passes > 0 ? A.passes : 1
const SUPPRESSIONS = (Array.isArray(A.suppressions) ? A.suppressions : []).filter(e => e && (e.claim || e.title))
const PACK = A.context_pack || ''
const ROLES = A.roles && A.roles.roles ? A.roles.roles : (A.roles || {})
const FINDER = ROLES.finder || {}
const MERGER = ROLES.merger || { model: 'opus', effort: 'high' }
const CHECKER = ROLES.checker || { model: 'haiku', effort: 'low' }
const RELOCATOR = ROLES.relocator || { count: 0 }
const RELOCATE = Number.isInteger(RELOCATOR.count) && RELOCATOR.count > 0

if (!REPO || !BRANCH || SLICES.length === 0) throw new Error('args.repo, args.branch and args.slices are required')
const owned = SLICES.flatMap(s => s.own)
if (new Set(owned).size !== owned.length) throw new Error('a file is owned by more than one slice')
if (A.authority_sensitive === true && A.host_policy_isolated !== true) {
  throw new Error('Trusted host policy isolation unavailable')
}

const opt = (role, extra) => {
  const o = { ...extra }
  if (role.model && role.model !== 'inherit') o.model = role.model
  if (role.effort && role.effort !== 'inherit') o.effort = role.effort
  return o
}

const COMMON = `You are reviewing a git branch in the repository at ${REPO} (use Bash with forward-slash paths, e.g. git -C ${REPO} ...). The branch is ${BRANCH}, pinned at commit ${REF}${SNAPSHOT ? ' (a snapshot of its uncommitted work: it is on no branch, so read it by this sha, never by the branch name)' : ''}; compare against ${BASE_REF} with the range ${RANGE}.${PATH ? ` Almost all changes are under ${PATH}.` : ''} Read files at the pinned commit with git -C ${REPO} show ${REF}:<path>, never from the working tree, and the base version with git -C ${REPO} show ${BASE_REF}:<path>; git -C ${REPO} diff ${RANGE} -- <path> shows what changed.${MECHANICAL ? ` Lint and test output for this branch is in ${MECHANICAL}; read it first. Do not report what it already reports (a lint message, a failing test) as a finding of its own; you may cite it as evidence for a deeper defect.` : ''}${DESIGN_DOCS.length ? ` Design and acceptance sources: ${DESIGN_DOCS.join(', ')}.` : ''}${RULE_FILES.length ? ` The team's own review rules are project rules, as binding as CLAUDE.md; read them before you start: ${RULE_FILES.map(r => r.read).join('; ')}.` : ''}${LIBRARIES.length ? ` Libraries the changed code imports from outside the repo, with where their source is: ${LIBRARIES.map(l => `${l.name} (${l.path || 'source not found'})`).join(', ')}. When correctness or safety depends on what a library does by default (what it logs or records, how it connects or verifies, retries, timeouts, defaults of arguments the branch leaves unset), read the library's source at that path before deciding, the in-house ones (not under site-packages) first. You may read those paths; read only.` : ''}${DECISIONS.length ? ` Standing decisions, quoted word for word; cite a decision only in these words, never broadened: ${DECISIONS.map(r => `"${r.decision}" (${r.date})`).join('; ')}.` : ''}${ACK.length ? ` Limitations the project's own docs already acknowledge (read the lines around each): ${ACK.map(a => `${a.path}:${a.line} "${a.text}"`).join('; ')}. One of these is still a defect when the code shows it; say in the claim that it is acknowledged and where, and set documented_at.` : ''}${CONTEXT ? ` Project facts (facts, not rules): ${CONTEXT}` : ''}${PACK ? ` A machine-built map of every changed Python symbol's definition and callers is at ${PACK} (JSON); use it to find callers, and verify against the code.` : ''} Do not edit any file. Do not run git commit, push, checkout, switch, stash or reset, and do not run the project's code.

Report defects only: something that is wrong or will go wrong (a bug, a data-loss or data-exposure risk, a security hole, an operational failure, a deploy or rollout step that will not work, documentation or a runbook that contradicts the code, a test that does not prove what it claims). Each needs a file path and line range, at the pinned target or in the base for deletions. Quote code only: never quote data rows, bind values, identifiers of people, or anything that could be a protected record. A project-rule finding must quote the governing rule or the standing decision that applies.${CANDIDATE_DOCS.length ? ` Candidate documents are evidence of proposed behavior and do not govern the verdict: ${CANDIDATE_DOCS.join(', ')}.` : ''} No style remarks, no praise, no suggestion without a concrete failure, and no defect that existed before the branch unless the branch makes it reachable or worse. Severity: high = wrong result, data loss, security or protected-data exposure, or blocks deploy; medium = failure under a realistic condition; low = minor correctness.

For each finding also give: impact (what goes wrong, for whom, and when, in one or two sentences); suggested_fix (the smallest change that removes the defect); rationale (why that fix rather than another). When more than one fix is reasonable, list the others in alternatives with their tradeoff, and set decision_needed=true. Always set decision_needed=true when the choice is between changing the code and changing a design document or a documented behaviour, when the fix removes or changes an argument, a signature or an option someone may rely on, or when it reverses something the commit messages show was deliberate. The user, not the harness, decides those.`

const FINDINGS = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          file: { type: 'string' },
          lines: { type: 'string' },
          severity: { type: 'string', enum: ['high', 'medium', 'low'] },
          claim: { type: 'string' },
          evidence: { type: 'string' },
          impact: { type: 'string' },
          suggested_fix: { type: 'string' },
          rationale: { type: 'string' },
          alternatives: {
            type: 'array',
            items: { type: 'object', properties: { option: { type: 'string' }, tradeoff: { type: 'string' } }, required: ['option'] },
          },
          decision_needed: { type: 'boolean' },
          documented_at: { type: 'string' },
          evidence_ref: { type: 'string', enum: ['base', 'target'] },
          related_files: { type: 'array', items: { type: 'string' } },
        },
        required: ['title', 'file', 'lines', 'severity', 'claim', 'evidence', 'impact', 'suggested_fix', 'rationale', 'decision_needed'],
      },
    },
    reviewed: { type: 'array', items: { type: 'string' } },
    notes: { type: 'string' },
  },
  required: ['findings', 'reviewed'],
}

const CHECK = {
  type: 'object',
  properties: {
    quote_found: { type: 'boolean' },
    actual_lines: { type: 'string' },
    changed_by_branch: { type: 'boolean' },
    note: { type: 'string' },
  },
  required: ['quote_found', 'changed_by_branch'],
}

const MERGE = {
  type: 'object',
  properties: {
    clusters: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          members: { type: 'array', items: { type: 'integer' } },
          keep: { type: 'integer' },
          reason: { type: 'string' },
        },
        required: ['members', 'keep'],
      },
    },
  },
  required: ['clusters'],
}

const checklist = CHECKLIST.length
  ? `\n\nAlso look for these kinds of defect where they apply to your files: ${CHECKLIST.map(d => d.title).join('; ')}.`
  : ''
const finderPrompt = (s, pass) => `${COMMON}

Your slice of the branch (${s.title}${PASSES > 1 ? `, pass ${pass + 1} of ${PASSES}` : ''}). Review every one of these files in full: ${s.own.join(', ')}.${(s.deleted || []).length ? ` These were deleted by the branch, so read them at the base and check what still depends on them: ${s.deleted.join(', ')}.` : ''}${(s.context || []).length ? ` Context, read as needed to judge your slice (callers, callees and the docs that describe it): ${s.context.join(', ')}.` : ''} You may read any other file at the pinned commit too. Report a defect when its main place is in your slice; name other places in the claim. A defect whose main place is a context file belongs to another slice: leave it out.${checklist}

List every defect you find, most severe first, each once. There is no cap. In reviewed, list every file of your slice you read in full.`

const checkPrompt = f => `A code reviewer cited evidence at a file and line range. Check it mechanically; do not judge whether the defect is real. Repository: ${REPO} (forward-slash paths). Do not edit anything; run only the commands below.

1. Read ${f.evidence_ref === 'base' ? BASE_REF : REF}:${f.file} for the cited lines ${f.lines}, using literal Git arguments. Take the first line of code in the evidence below, ignoring line-number prefixes, leading or trailing whitespace and "..." elisions. quote_found is true when that line appears in the output; otherwise search the whole file for it and put where it really is in actual_lines (empty if nowhere).
2. Run: git -C ${REPO} diff -U0 ${RANGE} -- ${f.file}. changed_by_branch is true when any hunk overlaps the cited lines (or actual_lines).

Evidence:
${f.evidence}`

const relocatePrompt = f => `A cheap check could not find a reviewer's quoted evidence at the cited lines. Look for it properly; do not judge whether the defect is real. Repository: ${REPO} (forward-slash paths), pinned at ${f.evidence_ref === 'base' ? BASE_REF : REF}. Do not edit anything; use only read-only git commands (git show, git grep -n -F) at that commit.

The evidence may quote several files or line ranges, or elide lines. For each quoted line of code (ignore line-number prefixes, surrounding whitespace and "..." elisions), find where it is at the pinned commit. quote_found is true when every quoted line exists in ${f.file} at lines ${f.lines} or in another file the finding or its evidence names${(f.related_files || []).length ? ` (${f.related_files.join(', ')})` : ''}. When they exist only at other lines of ${f.file}, give those lines in actual_lines. When a quoted line exists nowhere, quote_found is false and actual_lines is empty; say which line in note.
changed_by_branch is true when git -C ${REPO} diff -U0 ${RANGE} shows a hunk overlapping any location you matched.

Finding: ${f.title}
Claim: ${f.claim}
Evidence:
${f.evidence}`

const mergePrompt = group => `Reviewers found overlapping locations in the repository at ${REPO}, pinned at ${REF}. Merge only when the findings describe one defect: one root cause that one fix resolves. Read the pinned source at each location. Do not edit anything.

Return clusters covering every index exactly once. A finding that is a different defect from all the others is a cluster of one. For each cluster, keep is the member whose claim is the most accurate and complete; give a one-line reason.

${group.map(g => `[${g.i}] ${g.f.file} lines ${g.f.lines}; severity ${g.f.severity}
Title: ${g.f.title}
Claim: ${g.f.claim}`).join('\n\n')}`

// Line ranges in a finding's "lines" text, e.g. "143-149, 331-344" -> [[143,149],[331,344]].
const ranges = text => {
  const out = []
  for (const m of String(text || '').matchAll(/(\d+)(?:\s*[-–]\s*(\d+))?/g)) {
    const a = Number(m[1]), b = Number(m[2] || m[1])
    out.push([Math.min(a, b), Math.max(a, b)])
  }
  return out
}
const overlaps = (x, y) => x.some(([a, b]) => y.some(([c, e]) => a <= e && c <= b))
const normFile = p => String(p || '').trim().replace(/\\/g, '/').replace(/^\.\//, '').split(/[\s:]/)[0]
const RANK = { high: 3, medium: 2, low: 1 }
const LOWER = { high: 'medium', medium: 'low', low: 'low' }
const TIER = { grounded: 2, unverified: 1 }
const validFinding = f => f && ['title', 'file', 'lines', 'claim', 'evidence'].every(k => typeof f[k] === 'string') &&
  ['high', 'medium', 'low'].includes(f.severity)

// ---- Find: every slice, every pass, in parallel.
const jobs = SLICES.flatMap(s => Array.from({ length: PASSES }, (_, p) => ({ s, p, label: `find:${s.key}${PASSES > 1 ? `:${p + 1}` : ''}` })))
const replies = await parallel(jobs.map(j => () =>
  FINDER.count === 0 ? null : callAgent(finderPrompt(j.s, j.p), opt(FINDER, { label: j.label, phase: 'Find', schema: FINDINGS }))))
const failedPasses = []
const unreviewed = []
let raised = 0
const pool = []
jobs.forEach((j, k) => {
  const r = replies[k]
  if (!r || r.dispatchSkipped || !Array.isArray(r.findings)) {
    failedPasses.push(j.label)
    return
  }
  // A reported path may be repo-relative or shortened to the project folder: match on whole path suffixes.
  const read = (Array.isArray(r.reviewed) ? r.reviewed : []).map(normFile).filter(Boolean)
  const same = (a, b) => a === b || a.endsWith('/' + b) || b.endsWith('/' + a)
  const missed = j.s.own.filter(f => !read.some(x => same(normFile(f), x)))
  if (missed.length) unreviewed.push({ slice: j.s.key, pass: j.p + 1, files: missed })
  r.findings.filter(validFinding).forEach((f, n) => {
    raised++
    pool.push({ ...f, slice: j.s.key, dimension: j.s.key, pass: j.label, finding_id: `F-${j.s.key}${PASSES > 1 ? `-p${j.p + 1}` : ''}-${n + 1}` })
  })
})
// The ledger: a slice none of whose passes returned was not reviewed.
const notReviewed = SLICES.filter(s => jobs.every((j, k) => j.s !== s || failedPasses.includes(j.label))).map(s => s.key)

// ---- Merge: findings at the same file and overlapping lines go to the merger; a merged defect is kept once
// and counts how many passes raised it (corroboration ranks; it never filters).
const parent = pool.map((_, i) => i)
const root = i => (parent[i] === i ? i : (parent[i] = root(parent[i])))
const spans = pool.map(f => ranges(f.lines))
for (let i = 0; i < pool.length; i++) {
  for (let j = i + 1; j < pool.length; j++) {
    if (normFile(pool[i].file) === normFile(pool[j].file) && spans[i].length && spans[j].length && overlaps(spans[i], spans[j])) {
      parent[root(j)] = root(i)
    }
  }
}
const groups = {}
pool.forEach((_, i) => { (groups[root(i)] = groups[root(i)] || []).push(i) })
const keepOf = pool.map((_, i) => i)
let mergeAgents = 0
let unavailableMerges = 0
await parallel(Object.values(groups).filter(g => g.length > 1).map(g => async () => {
  if (MERGER.count === 0) return
  const res = await callAgent(mergePrompt(g.map(i => ({ i, f: pool[i] }))),
    opt(MERGER, { label: `merge:${normFile(pool[g[0]].file).split('/').pop()}`, phase: 'Merge', schema: MERGE }))
  mergeAgents++
  if (!res || res.dispatchSkipped || !Array.isArray(res.clusters)) { unavailableMerges++; return }
  const allowed = new Set(g)
  const seen = new Set()
  for (const c of res.clusters) {
    const members = (c.members || []).filter(i => allowed.has(i) && !seen.has(i))
    if (members.length < 2) continue
    const keep = members.includes(c.keep) ? c.keep : members[0]
    members.forEach(i => { seen.add(i); keepOf[i] = keep })
  }
}))
const jwords = text => new Set(String(text || '').toLowerCase().match(/[a-z0-9]+/g) || [])
const jaccard = (x, y) => (x.size && y.size ? [...x].filter(w => y.has(w)).length / new Set([...x, ...y]).size : 0)
// Same algorithm and thresholds as scripts/suppress.py (the tested post-filter).
const suppressedBy = f => {
  const fw = jwords(`${f.title} ${f.claim}`)
  const ff = normFile(f.file)
  let best = null, bestSim = 0
  for (const e of SUPPRESSIONS) {
    const sim = jaccard(fw, jwords(`${e.title} ${e.claim}`))
    const bar = ff && ff === normFile(e.file) ? 0.5 : 0.8
    if (sim >= bar && sim > bestSim) { best = e; bestSim = sim }
  }
  return best ? { ...best, similarity: Math.round(bestSim * 1000) / 1000 } : null
}
let mergedAway = 0
const distinct = []
const suppressed = []
pool.forEach((f, i) => {
  if (keepOf[i] !== i) { mergedAway++; return }
  const others = pool.filter((_, j) => j !== i && keepOf[j] === i)
  const merged = {
    ...f,
    corroboration: new Set([f.pass, ...others.map(o => o.pass)]).size,
    also_raised_by: others.map(o => ({ dimension: o.slice, title: o.title, lines: o.lines })),
    severity: others.reduce((s, o) => (RANK[o.severity] > RANK[s] ? o.severity : s), f.severity),
    documented_at: f.documented_at || (others.find(o => o.documented_at) || {}).documented_at,
  }
  const match = suppressedBy(merged)
  if (match) { suppressed.push({ ...merged, from: 'confirmed', matched: match }); return }
  distinct.push(merged)
})

// ---- Ground: is the evidence at the cited lines, in code the branch changed? The tier ranks the finding;
// a failed or missing check leaves the finding in the report as unverified.
let quoteMisses = 0
let relocated = 0
let checkFailures = 0
const grounded = await parallel(distinct.map(f => async () => {
  let chk = CHECKER.count === 0 ? null : await callAgent(checkPrompt(f), opt(CHECKER, { label: `check:${f.slice}:${f.title.slice(0, 32)}`, phase: 'Ground', schema: CHECK }))
  if (chk && !chk.dispatchSkipped && typeof chk.quote_found === 'boolean' && !chk.quote_found && !chk.actual_lines && RELOCATE) {
    const again = await callAgent(relocatePrompt(f), opt(RELOCATOR, { label: `relocate:${f.slice}:${f.title.slice(0, 32)}`, phase: 'Ground', schema: CHECK }))
    if (again && typeof again.quote_found === 'boolean' && (again.quote_found || again.actual_lines)) { chk = again; relocated++ }
  }
  const valid = chk && !chk.dispatchSkipped && typeof chk.quote_found === 'boolean'
  if (!valid) checkFailures++
  const found = valid && (chk.quote_found || !!chk.actual_lines)
  if (valid && !found) quoteMisses++
  const tier = found ? 'grounded' : 'unverified'
  const introduced = found ? (f.evidence_ref === 'base' || !!chk.changed_by_branch) : null
  return {
    ...f,
    lines: found && !chk.quote_found && chk.actual_lines ? chk.actual_lines : f.lines,
    tier,
    introduced,
    check: !valid ? 'check unavailable' : found ? (chk.quote_found ? 'quote at the cited lines' : `quote found at ${chk.actual_lines}`) : 'quote not found',
    severity_shown: tier === 'unverified' ? LOWER[f.severity] : f.severity,
  }
}))

// Fix-first order: shown severity, then tier, then how many passes raised it, then slice and file. This is
// render_report.ordered_confirmed's key, so the order here and every rendered number agree.
const cmpText = (x, y) => (x < y ? -1 : x > y ? 1 : 0)
grounded.sort((a, b) => RANK[b.severity_shown] - RANK[a.severity_shown] || TIER[b.tier] - TIER[a.tier] ||
  b.corroboration - a.corroboration || cmpText(String(a.slice || ''), String(b.slice || '')) ||
  cmpText(String(a.file || ''), String(b.file || '')))
const tierText = f => `${f.tier}${f.introduced === false ? ', not in changed lines' : ''}; ${f.corroboration} pass${f.corroboration > 1 ? 'es' : ''}`
const confirmed = grounded.map(f => ({
  finding_id: f.finding_id, dimension: f.slice, title: f.title, file: f.file, lines: f.lines,
  severity: f.severity_shown, severity_raised: f.severity, status: 'confirmed', tier: f.tier, introduced: f.introduced,
  corroboration: f.corroboration, confidence: f.corroboration, claim: f.claim, documented_at: f.documented_at,
  also_raised_by: f.also_raised_by, evidence: f.evidence, impact: f.impact, suggested_fix: f.suggested_fix,
  rationale: f.rationale, alternatives: f.alternatives || [], decision_needed: !!f.decision_needed,
  votes: tierText(f), reasons: [],
}))
const byTier = t => confirmed.filter(f => f.tier === t).length
const notes = [
  ...notReviewed.map(k => ({ dimension: k, notes: `NOT REVIEWED: no pass for slice ${k} returned. Rerun the review for its files.` })),
  ...unreviewed.map(u => ({ dimension: u.slice, notes: `Pass ${u.pass} did not report reading: ${u.files.join(', ')}.` })),
  ...SLICES.flatMap(s => jobs.map((j, k) => j.s === s && replies[k]?.notes ? { dimension: s.key, notes: replies[k].notes } : null)).filter(Boolean),
]
const incomplete = notReviewed.length || unreviewed.length || failedPasses.length || skippedDispatches || checkFailures || unavailableMerges
log(`raised ${raised}, merged ${mergedAway}, distinct ${distinct.length}, suppressed ${suppressed.length}, grounded ${byTier('grounded')}, unverified ${byTier('unverified')}, slices not reviewed ${notReviewed.length}`)
return {
  schema: 'brahma-review-v3',
  meta: { repo: REPO, base: BASE, branch: BRANCH, range: RANGE, path: PATH, input_id: INPUT_ID, target_sha: HEAD_SHA,
          snapshot: SNAPSHOT, head_sha: HEAD_SHA ? `${HEAD_SHA}${SNAPSHOT ? ' (snapshot of uncommitted work)' : ''}` : '(not pinned)',
          base_sha: BASE_SHA || '(not pinned)', slices: SLICES.map(s => ({ key: s.key, title: s.title, files: s.own.length, lines: s.lines })),
          passes: PASSES, roles: ROLES, finder_model: FINDER.model || 'inherit', merger_model: MERGER.model || 'inherit',
          checker_model: CHECKER.model || 'inherit', dimensions: SLICES.map(s => s.key), checklist: CHECKLIST.map(d => d.key || d.title),
          agents: Object.values(dispatchCounts).reduce((a, b) => a + b, 0),
          rule_files: RULE_FILES.map(r => `${r.ref}:${r.path}`), libraries: LIBRARIES.map(l => l.name),
          acknowledged: ACK.map(a => `${a.path}:${a.line}`), decisions: DECISIONS.length },
  coverage: { status: incomplete ? 'incomplete' : 'completed_assignments', ledger_files: owned.length,
    not_reviewed: notReviewed, unreported_reads: unreviewed, failed_passes: failedPasses, skipped_dispatches: skippedDispatches,
    unavailable_merges: unavailableMerges, check_failures: checkFailures, relocated_quotes: relocated,
    duplicates_removed: mergedAway, distinct_candidates: distinct.length + suppressed.length,
    suppressed_before_grounding: suppressed.length, dispatches: dispatchCounts,
    reconciled: raised === mergedAway + distinct.length + suppressed.length },
  inconclusive: [],
  continuation: null,
  cap_excluded: [],
  numbers: { raised, merged: mergedAway, findings: confirmed.length, grounded: byTier('grounded'),
             unverified: byTier('unverified'), quote_misses: quoteMisses, suppressed: suppressed.length,
             failed_passes: failedPasses.length, slices_not_reviewed: notReviewed.length },
  confirmed,
  refuted: [],
  design_questions: [],
  below_confidence: [],
  suppressed,
  arbiter: { ran: false, rulings: [], final_read: false, observations: [], note: '' },
  edge_cases: [],
  tables: [],
  notes,
  dropped: [],
}
