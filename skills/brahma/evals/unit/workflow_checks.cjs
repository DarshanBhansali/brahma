const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
const root = path.resolve(__dirname, '..', '..');
async function run(file, args, respond) {
  const source = fs.readFileSync(path.join(root, 'assets', file), 'utf8').replace('export const meta', 'const meta');
  const calls = [];
  const fn = new AsyncFunction('args', 'agent', 'parallel', 'log', source);
  const result = await fn(args, async (prompt, options) => { calls.push(options.label); return respond(prompt, options); }, jobs => Promise.all(jobs.map(j => j())), () => {});
  if(file==='review.workflow.js') {
    assert.equal(result.coverage.reconciled,true);
    assert.equal(result.meta.agents,calls.length);
    assert.equal(typeof result.meta.roles,'object');
    assert.equal(result.numbers.findings,result.numbers.grounded+result.numbers.unverified);
  }
  return {result, calls};
}
(async()=>{
  let r;
  // ---- review: slices, merge by location, grounding tiers (nothing deleted by a check).
  const finding={title:'Last row lost',file:'a.py',lines:'1',severity:'high',claim:'drops row',evidence:'rows[:-1]',impact:'missing row',suggested_fix:'return rows',rationale:'preserve all',decision_needed:false};
  const slices=[{key:'s1-a',title:'a',own:['a.py'],context:['b.py'],lines:10},{key:'s2-b',title:'b',own:['b.py'],context:[],lines:5}];
  const args={repo:'fixture',branch:'head',base:'base',head_sha:'abc',base_sha:'def',slices,roles:{}};
  const own=p=>slices.find(s=>p.includes('these files in full: '+s.own.join(', ')));
  const respond=(p,o)=>o.label.startsWith('find:s1')?{findings:[finding],reviewed:['a.py']}:
    o.label.startsWith('find:')?{findings:[{...finding,title:'Bad join',file:'b.py',lines:'3',severity:'medium'}],reviewed:['b.py']}:
    o.label.startsWith('check:')?{quote_found:true,changed_by_branch:true}:null;
  r=await run('review.workflow.js',args,respond);
  assert.deepEqual(r.calls.filter(c=>c.startsWith('find:')).sort(),['find:s1-a','find:s2-b']);
  assert.equal(r.result.confirmed.length,2); assert.ok(r.result.confirmed.every(f=>f.tier==='grounded'&&f.introduced===true));
  assert.equal(r.result.confirmed[0].title,'Last row lost'); assert.equal(r.result.coverage.status,'completed_assignments');
  assert.match(r.result.confirmed[0].votes,/grounded; 1 pass/);
  // A failed check keeps the finding, unverified and shown one severity lower, after grounded findings of that severity.
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('check:s1')?null:respond(p,o));
  const lost=r.result.confirmed.find(f=>f.title==='Last row lost');
  assert.equal(lost.tier,'unverified'); assert.equal(lost.severity,'medium'); assert.equal(lost.severity_raised,'high');
  assert.equal(r.result.confirmed[0].title,'Bad join'); assert.equal(r.result.coverage.status,'incomplete');
  // A quote miss gets one stronger re-locate pass before it is unverified.
  const miss=found=>(p,o)=>o.label.startsWith('check:')?{quote_found:false,changed_by_branch:false}:
    o.label.startsWith('relocate:')?(found?{quote_found:false,actual_lines:'7-9',changed_by_branch:true}:{quote_found:false,changed_by_branch:false}):respond(p,o);
  r=await run('review.workflow.js',{...args,roles:{relocator:{count:1}}},miss(true));
  assert.ok(r.result.confirmed.every(f=>f.tier==='grounded'&&f.lines==='7-9')); assert.equal(r.result.coverage.relocated_quotes,2);
  r=await run('review.workflow.js',{...args,roles:{relocator:{count:1}}},miss(false));
  assert.ok(r.result.confirmed.every(f=>f.tier==='unverified')); assert.equal(r.result.numbers.quote_misses,2);
  r=await run('review.workflow.js',args,miss(true));
  assert.equal(r.calls.filter(c=>c.startsWith('relocate:')).length,0); assert.ok(r.result.confirmed.every(f=>f.tier==='unverified'));
  // Quote found outside the branch's changes: grounded, flagged not introduced.
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('check:')?{quote_found:true,changed_by_branch:false}:respond(p,o));
  assert.ok(r.result.confirmed.every(f=>f.introduced===false)); assert.match(r.result.confirmed[0].votes,/not in changed lines/);
  // Two slices at one place: the merger keeps one, with corroboration 2 and the worst severity.
  const same=(p,o)=>o.label.startsWith('find:')?{findings:[{...finding,severity:o.label.includes('s2')?'high':'low'}],reviewed:own(p).own}:respond(p,o);
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('merge:')?{clusters:[{members:[0,1],keep:0}]}:same(p,o));
  assert.equal(r.result.confirmed.length,1); assert.equal(r.result.confirmed[0].corroboration,2);
  assert.equal(r.result.confirmed[0].severity,'high'); assert.equal(r.result.numbers.merged,1);
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('merge:')?{clusters:[{members:[0],keep:0},{members:[1],keep:1}]}:same(p,o));
  assert.equal(r.result.confirmed.length,2);
  // Passes per slice: each slice read N times; agreeing passes corroborate.
  const all=p=>{const m=[...p.matchAll(/^\[(\d+)\]/gm)].map(x=>Number(x[1]));return {clusters:[{members:m,keep:m[0]}]};};
  r=await run('review.workflow.js',{...args,passes:2},(p,o)=>o.label.startsWith('merge:')?all(p):respond(p,o));
  assert.equal(r.calls.filter(c=>c.startsWith('find:')).length,4); assert.ok(r.calls.includes('find:s1-a:2'));
  assert.ok(r.result.confirmed.every(f=>f.corroboration===2));
  // The ledger: a slice with no returned pass is NOT REVIEWED; a file not reported read is listed.
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('find:s2')?null:respond(p,o));
  assert.deepEqual(r.result.coverage.not_reviewed,['s2-b']); assert.equal(r.result.coverage.status,'incomplete');
  assert.ok(r.result.notes.some(n=>n.notes.startsWith('NOT REVIEWED')));
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('find:s1')?{findings:[finding],reviewed:[]}:respond(p,o));
  assert.deepEqual(r.result.coverage.unreported_reads,[{slice:'s1-a',pass:1,files:['a.py']}]);
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('find:s1')?{findings:[finding],reviewed:['src/x/a.py']}:respond(p,o));
  assert.deepEqual(r.result.coverage.unreported_reads,[]);
  await assert.rejects(()=>run('review.workflow.js',{...args,slices:[...slices,{key:'s3',title:'dup',own:['a.py']}]},respond),/more than one slice/);
  await assert.rejects(()=>run('review.workflow.js',{...args,slices:[]},respond),/slices are required/);
  // Look-alikes of declined findings are shelved before grounding.
  r=await run('review.workflow.js',{...args,suppressions:[{file:'a.py',title:finding.title,claim:finding.claim}]},respond);
  assert.equal(r.result.suppressed.length,1); assert.equal(r.result.confirmed.length,1); assert.equal(r.calls.filter(c=>c.startsWith('check:')).length,1);
  // The slice prompt names its files, context and checklist; deleted files are read at the base.
  let prompt='';
  r=await run('review.workflow.js',{...args,slices:[{...slices[0],deleted:['old.py']},slices[1]],dimensions:[{key:'sql',title:'SQL privileges'}]},(p,o)=>{ if(o.label==='find:s1-a') prompt=p; return respond(p,o); });
  assert.match(prompt,/these files in full: a\.py/); assert.match(prompt,/Context, read as needed .*: b\.py/); assert.match(prompt,/SQL privileges/);
  assert.match(prompt,/deleted by the branch.*old\.py/); assert.match(prompt,/There is no cap/);
  // A dispatch allowance stops the run as incomplete, never silently.
  r=await run('review.workflow.js',{...args,dispatch_limit:1},respond);
  assert.equal(r.result.coverage.status,'incomplete'); assert.ok(r.result.coverage.skipped_dispatches>0);
  // A finding without a valid severity is malformed and not counted.
  r=await run('review.workflow.js',args,(p,o)=>o.label.startsWith('find:s1')?{findings:[{...finding,severity:'urgent'}],reviewed:['a.py']}:respond(p,o));
  assert.equal(r.result.numbers.raised,1);
  // Ties are ordered by slice then file, as render_report numbers them ("s11" before "s2" as text).
  const tieSlices=[{key:'s2-load',title:'l',own:['a.py'],context:[],lines:1},{key:'s11-write',title:'w',own:['z.md'],context:[],lines:1}];
  r=await run('review.workflow.js',{...args,slices:tieSlices},(p,o)=>o.label==='find:s2-load'?{findings:[{...finding,severity:'medium'}],reviewed:['a.py']}:
    o.label==='find:s11-write'?{findings:[{...finding,file:'z.md',severity:'medium',title:'Doc wrong'}],reviewed:['z.md']}:respond(p,o));
  assert.deepEqual(r.result.confirmed.map(f=>f.dimension),['s11-write','s2-load']);
  // Comment check: every pass sees every batch, results carry their pass, a checker's stray numbers are dropped.
  const cArgs={repo:'fixture',head_sha:'abc',batches:[{key:'01',path:'b1.json',n:[1,2]},{key:'02',path:'b2.json',n:[3]}],passes:3,roles:{commenter:{model:'haiku'}}};
  r=await run('comment_check.workflow.js',cArgs,(p,o)=>({results:(o.label.endsWith(':01')?[1,2,9]:[3]).map(n=>({n,decision:'SKIP',reason:'r'}))}));
  assert.equal(r.calls.length,6); assert.equal(r.result.results.length,9); assert.deepEqual([...new Set(r.result.results.map(x=>x.pass))],[1,2,3]);
  assert.equal(r.result.failed.length,0);
  r=await run('comment_check.workflow.js',cArgs,(p,o)=>o.label==='comment:p2:02'?null:{results:[]});
  assert.deepEqual(r.result.failed,['p2:02']);
  let cPrompt=''; await run('comment_check.workflow.js',{...cArgs,passes:1},(p)=>{cPrompt=p;return {results:[]}});
  assert.match(cPrompt,/under 380 characters/); assert.match(cPrompt,/\*\*Priority:\*\* your severity/); assert.match(cPrompt,/severity, for POST and SKIP alike/); assert.match(cPrompt,/\*\*Claim\/impact:\*\*/); assert.match(cPrompt,/\*\*Proposed fix:\*\*/); assert.match(cPrompt,/do not post anything/);
  await assert.rejects(()=>run('comment_check.workflow.js',{...cArgs,batches:[]},()=>({results:[]})),/required/);
  console.log('Workflow acceptance regression scenarios passed');
})().catch(e=>{console.error(e);process.exit(1)});
