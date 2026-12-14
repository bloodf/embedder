// The command tracker (B-04/B-05): one per action, unknown after the timeout, no automatic retry, late answers.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Tracker, type Notice } from '../../src/core/tracker.ts';

function setup() {
  let now = 0;
  const timers: { at: number; fn: () => void }[] = [];
  const sends: { cmd: string; resolve: (v: unknown) => void; reject: (e: unknown) => void }[] = [];
  const clock = { now: () => now, setTimeout: (fn: () => void, ms: number) => { timers.push({ at: now + ms, fn }); return 0; } };
  // The page's toasts as the tracker sees them: a notice with the key of one shown replaces it.
  const notices: Notice[] = [];
  const sink = (n: Notice) => { const i = n.key ? notices.findIndex(x => x.key === n.key) : -1; if (i >= 0) notices.splice(i, 1); notices.push(n); };
  const tr = new Tracker((cmd) => new Promise((resolve, reject) => sends.push({ cmd, resolve, reject })), (k, p) => `${k} ${JSON.stringify(p)}`, sink, clock);
  const advance = async (ms: number) => { now += ms; for (const t of timers.filter(t => t.at <= now)) { timers.splice(timers.indexOf(t), 1); t.fn(); } await new Promise(r => setImmediate(r)); };
  return { tr, sends, advance, notices };
}

test('a second press while waiting sends nothing; success clears the pending state', async () => {
  const { tr, sends, notices } = setup();
  const a = tr.run({ key: 'pause', label: 'Pause', cmd: 'pause', okText: 'Pausing' });
  assert.deepEqual(await tr.run({ key: 'pause', label: 'Pause', cmd: 'pause' }), { ok: false, reason: 'busy' });
  assert.equal(sends.length, 1); assert.ok(tr.isBusy('pause'));
  sends[0].resolve(true);
  assert.deepEqual(await a, { ok: true, result: true });
  assert.ok(!tr.isBusy('pause'));
  assert.deepEqual(notices, [{ kind: 'success', text: 'Pausing', key: 'pause' }]);
});

test('no answer: unknown outcome, no retry; a late answer replaces it', async () => {
  const { tr, sends, advance, notices } = setup();
  const a = tr.run({ key: 'cancel', label: 'Cancel', cmd: 'cancel', timeoutMs: 15000 });
  await advance(15000);
  assert.deepEqual(await a, { ok: false, reason: 'timeout' });
  assert.equal(sends.length, 1, 'never retried');
  assert.equal(notices.length, 1); assert.equal(notices[0].kind, 'unknown'); assert.equal(notices[0].key, 'cancel');
  assert.ok(!tr.isBusy('cancel'), 'the user may decide again');
  sends[0].reject(new Error('printer busy'));
  await advance(0);
  assert.equal(notices.length, 1, 'the late answer takes the place of the unknown one'); assert.equal(notices[0].kind, 'error');
  assert.match(notices[0].text, /msg.lateError/);
});

test('a late reply hands its result back to the requesting operation just once', async () => {
  const { tr, sends, advance, notices } = setup();
  const results: string[] = [];
  const a = tr.run<string>({ key: 'load', label: 'Load', cmd: 'load', onLate: result => { results.push(result); return false; } });
  await advance(20_000);
  assert.deepEqual(await a, { ok: false, reason: 'timeout' });
  sends[0].resolve('project B');
  await advance(0);
  assert.deepEqual(results, ['project B']);
  assert.equal(notices.length, 1);
  assert.equal(notices[0].kind, 'unknown', 'a stale operation suppressed the generic completion');
});

test('errors are said; E-stop may be pressed again while waiting', async () => {
  const { tr, sends, notices } = setup();
  const e1 = tr.run({ key: 'estop', label: 'E-stop', cmd: 'emergency_stop', allowRepeat: true });
  const e2 = tr.run({ key: 'estop', label: 'E-stop', cmd: 'emergency_stop', allowRepeat: true });
  assert.equal(sends.length, 2);
  sends[0].reject(new Error('unreachable')); sends[1].resolve(true);
  await e1; await e2;
  assert.ok(notices.some(n => n.kind === 'error' && /msg.failed/.test(n.text)), 'error said');
});

test('{confirmed: false} shows the "sent, waiting" text, not success; {confirmed: true} and other answers show success', async () => {
  const { tr, sends, notices } = setup();
  const a = tr.run({ key: 'a', label: 'A', cmd: 'a', okText: 'done', sentText: 'sent' });
  sends[0].resolve({ confirmed: false }); await a;
  assert.deepEqual(notices.map(n => [n.kind, n.text]), [['info', 'sent']]);
  const b = tr.run({ key: 'b', label: 'B', cmd: 'b', okText: 'done', sentText: 'sent' });
  sends[1].resolve({ confirmed: true }); await b;
  const c = tr.run({ key: 'c', label: 'C', cmd: 'c', okText: 'done', sentText: 'sent' });
  sends[2].resolve(true); await c;
  assert.deepEqual(notices.map(n => [n.kind, n.text]), [['info', 'sent'], ['success', 'done'], ['success', 'done']]);
});

test('an error carries its technical text beside the sentence; a background command is marked as one', async () => {
  const { tr, sends, notices } = setup();
  const a = tr.run({ key: 'apply', label: 'Apply', cmd: 'apply' });
  assert.equal(tr.pending.get('apply')?.background, undefined, 'a command the user asked for');
  sends[0].reject(Object.assign(new Error('Something went wrong'), { detail: "internal: KeyError: 'x'" }));
  await a;
  assert.deepEqual(notices.map(n => [n.kind, n.detail, /KeyError/.test(n.text)]), [['error', "internal: KeyError: 'x'", false]], 'the detail is beside the text, never in it');
  const b = tr.run({ key: 'copies', label: 'Copies', cmd: 'copies.status', background: true, quiet: true });
  assert.equal(tr.pending.get('copies')?.background, true, 'so the page never says it is still working');
  sends[1].reject(new Error('no'));
  assert.deepEqual(await b, { ok: false, reason: 'error', error: 'no' });
  assert.equal(notices.length, 1, 'a quiet command says nothing itself');
});
