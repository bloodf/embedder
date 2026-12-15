// The Embed flow: load the project copy, pull the selected object's meshes, plan pockets on click, move them, stage,
// apply, open. Mesh arrays never enter Vue state: they live in `meshes` and the page is told through s.mesh.version.
import { computed } from 'vue';
import * as bridge from '../core/bridge';
import { t, tn, tMaybe, insertLabel } from '../core/i18n';
import { ask } from '../core/dialog';
import { pullPart, type PartMesh } from '../core/mesh';
import type { Hit } from '../core/pick';
import { blockedKept, customComplete, customDims, embeddedBlock, formOf, hitOf, othersOf, planArgs, restage, stage, unstage, toggle, verdict, withoutAutoFridge } from './logic';
import { s, tracker, notifyFailed, leavePreset, PluginError, hello, loadPresets } from './store';
import type { ApplyResult, Plan, PlanArgs, Project, Staged } from './types';

const LONG_MS = 300_000;   // loading or writing a big project copy
const PLAN_WAIT_MS = 1500;   // a plan that has not answered by then no longer holds the next one back
const LIVE_PLAN_MS = 100;    // while a pocket slides (a drag, a held arrow key) a new plan is asked at most this often
const meshes = new Map<number, PartMesh[]>();
let pullToken = 0;
// Planning the pocket in hand: the request that counts, when the one still out was sent (0: none), when the last one
// was sent, whether a forced plan was asked while one was out, the arguments asked last (asking the same again is
// skipped) and the timer of a plan that waits for its turn.
let planToken = 0;
let replanToken = 0;   // the newest replanStaged round: an older one that answers after it never writes its rows
let planOut = 0;
let planSent = 0;
let planAgain = false;
let planKey = '';
let planTimer: ReturnType<typeof setTimeout> | undefined;
const kept = new Map<number, number>();   // per pocket of the list: the newest keepMove, whose answer alone counts
let dragFrom: Pick<typeof s, 'hit' | 'plan' | 'planArgs' | 'center'> | null = null;

export const meshesOf = (object: number): PartMesh[] => meshes.get(object) ?? [];
export const currentObject = () => (s.project && s.object != null ? s.project.objects[s.object] ?? null : null);

// Every entry is a pickable instance. Pockets belong to the model id, even when only some copies print.
export const targets = computed(() => {
  const entries = s.project?.objects ?? [];
  const copies = new Map<string, number>(), names = new Map<string, string | null>();
  for (const { id, name } of entries) {
    copies.set(id, (copies.get(id) ?? 0) + 1);
    names.set(name, names.has(name) && names.get(name) !== id ? null : id);
  }
  const options = entries.map(o => {
    const n = copies.get(o.id)!;
    const name = names.get(o.name) === null ? o.name + ' #' + o.id : o.name;
    const label = n > 1 || o.instance ? t('obj.instance', { name, n: o.instance + 1 }) : name;
    const scope = n > 1 || o.embedded_block === 'instances_other_plate' ? tn('obj.shared', n) : '';
    return { value: o.object, name, label, scope };
  });
  return { count: copies.size, options };
});

// Older hosts only report the transform problem in a plan, in either mode.
export const bothBlocked = computed(() => {
  const obj = currentObject();
  const code = obj?.blocked_for_both ?? s.plan?.blocked?.code ?? obj?.embedded_block;
  return code === 'invalid_transform' || code === 'instances_differ' ? t(`block.${code}`) : '';
});

export const selectedStale = () => s.staged.some(x => x.key === s.selected && x.stale);

let loadToken = 0;
interface Writing { project: Project; args: Record<string, unknown>; attempt: number; saved?: boolean }
let writing: Writing | null = null;
export const applying = () => tracker.isBusy('apply') || s.applyUnknown;

function loaded(project: Project): void {
  if (s.project) bridge.cancelReads(s.project.job);
  meshes.clear();
  kept.clear();
  pullToken++;
  replanToken++;
  writing = null;
  s.mesh = { ...s.mesh, state: 'idle', done: 0, total: 0 };
  Object.assign(s, { project, object: null, staged: [], remove: [], result: null, opened: '',
    moves: 0, replanning: false, applyUnknown: false, loadUnknown: false });
  letGo();
  if (project.objects.length) void selectObject(0);
}

export async function loadProject(): Promise<void> {
  if (s.loading || tracker.isBusy('apply')) return;
  const token = ++loadToken;
  const cut = ++pullToken;
  const current = () => token === loadToken;
  const wasUnknown = s.loadUnknown;
  const failed = () => {
    s.loadUnknown = wasUnknown;
    if (!wasUnknown && pullToken === cut && s.mesh.state === 'loading' && s.object != null) void pullMeshes(s.project, s.object);
  };
  s.loading = { done: 0, total: 0 };
  const r = await tracker.run<Project>({ key: 'load', label: t('act.load'), cmd: 'project.load', timeoutMs: LONG_MS,
    onLate: project => { if (!current()) return false; loaded(project); return true; },
    onLateError: () => { if (!current()) return false; failed(); return true; } });
  if (!current()) return;
  s.loading = null;
  if (r.ok) {
    loaded(r.result);
    if (wasUnknown) tracker.notify('info', t('msg.lateOk', { action: t('act.load') }), 'load');
  }
  else if (r.reason === 'timeout') s.loadUnknown = true;
  else failed();
}

export async function selectObject(k: number): Promise<void> {
  const project = s.project;
  const obj = project?.objects[k];
  if (!project || !obj) return;
  letGo();
  s.object = k;
  if (!bothBlocked.value && embeddedBlock(obj, null, project.blocks) && s.mode === 'embedded') s.mode = 'open';
  if (meshes.has(k)) {
    pullToken++;   // a pull still running for the object left must not mark this one loading or failed
    s.mesh = { ...s.mesh, state: 'ready', version: s.mesh.version + 1 };
    return;
  }
  await pullMeshes(project, k);
}

async function pullMeshes(project: Project | null, k: number): Promise<void> {
  const obj = project?.objects[k];
  if (!project || !obj) return;
  const token = ++pullToken;
  const total = obj.parts.reduce((n, p) => n + p.pos_chunks + p.idx_chunks, 0);
  s.mesh = { ...s.mesh, state: 'loading', done: 0, total };
  try {
    const out: PartMesh[] = [];
    for (const p of obj.parts) {
      const fetch = (kind: 'pos' | 'idx', i: number) => bridge.command('mesh.chunk', { job: project.job, object: k, part: p.part, kind, i });
      out.push(await pullPart(fetch, p, () => { if (token === pullToken) s.mesh = { ...s.mesh, done: s.mesh.done + 1 }; }));
      if (token !== pullToken) return;   // another object (or project) was chosen meanwhile
    }
    meshes.set(k, out);
    s.mesh = { ...s.mesh, state: 'ready', version: s.mesh.version + 1 };
  } catch (e) {
    if (token !== pullToken) return;
    s.mesh = { ...s.mesh, state: 'error' };
    notifyFailed(t('act.mesh'), e);
  }
}

/** One passing line about the pocket in hand (the face ends there, the pocket went back), shown with its plan. A banner
 *  above the page would push the 3D view down under the pointer that just dropped the pocket. */
function note(text: string | null): void {
  s.note = text ?? '';
}

/** The pocket in hand changed or was let go: an answer still on its way is not for it. `planned`: what is in hand now. */
function forgetPlans(planned: PlanArgs | null = null): void {
  planToken++;
  planOut = 0;
  s.planning = false;
  planAgain = false;
  planKey = planned ? JSON.stringify(planned) : '';
  clearTimeout(planTimer);
  planTimer = undefined;
}

/** Nothing in hand: no new pocket being placed, no pocket of the list selected. */
function letGo(): void {
  keepMove();
  forgetPlans();
  dragFrom = null;
  Object.assign(s, { selected: null, dragging: false, hit: null, plan: null, planArgs: null, note: '' });
  leavePreset();   // nothing in hand: the form leaves a preset deleted meanwhile, whatever let go
}

/** Put a pocket of the list in hand as it is in the list: the form shows what it was planned with. */
function takeStaged(x: Staged): void {
  if (s.selected !== x.key) keepMove();
  forgetPlans(x.args);
  Object.assign(s, { selected: x.key, ...formOf(x.args, s.insert.preset), hit: hitOf(x.args), plan: x.plan, planArgs: x.args });
}

/** The pocket of the list in hand is let go while its last change is not its row yet (a drop, an arrow key or a
 *  setting whose plan is out or not even asked): plan that change for the row, which takes the answer, or stays as it
 *  was and says why. Called before the pocket in hand changes, so the answer is bound to the row, not to the hand. */
function keepMove(): void {
  const project = s.project, x = s.staged.find(p => p.key === s.selected), args = argsInHand();
  if (!project || !x || !args || JSON.stringify(args) === JSON.stringify(x.args)) return;
  const others = othersOf(s.staged, x.key), gen = (kept.get(x.key) ?? 0) + 1;
  kept.set(x.key, gen);
  // Reloaded, let go again with a newer move, removed, changed again, or back in hand (what the hand shows wins).
  const current = () => s.project === project && kept.get(x.key) === gen;
  s.moves++;
  bridge.command('pocket.plan', { job: project.job, ...args, ...(others.length ? { others } : {}), ...(s.remove.length ? { remove: s.remove } : {}) }).then((plan: Plan) => {
    if (!current() || s.selected === x.key || !s.staged.includes(x)) return;
    if (plan.blocked) tracker.notify('info', t('edit.back', { reason: tMaybe(`block.${plan.blocked.code}`, plan.blocked.detail || plan.blocked.code) }));
    else {
      s.staged = restage(s.staged, x.key, args, plan);
      if (args.fridge) void refreshFridge(args.object, x.key);
    }
  }, e => {
    if (!current() || s.selected === x.key || !s.staged.includes(x)) return;
    s.staged = s.staged.map(row => row === x ? { ...x, args, stale: true } : row);
    notifyFailed(t('act.plan'), e);
  }).finally(() => { if (s.project === project) s.moves--; });
}

/** Take a pocket of the list in hand (a click on its row or on its marker in the 3D view): the form then changes that
 *  pocket in place, and it can be dragged, nudged and turned. null (or a pocket that is gone) lets go of the one in hand. */
export function selectStaged(key: number | null): void {
  const x = s.staged.find(p => p.key === key);
  note(null);
  if (!x) {
    if (s.selected != null) letGo();
    return;
  }
  if (x.args.object !== s.object) void selectObject(x.args.object);   // shows its object; state is set before the meshes come
  takeStaged(x);
}

/** A click on a face (or the fallback's centre pick): plan a new pocket there. A pocket of the list that was in hand is
 *  let go: a click never moves it, only a drag or the arrow keys do. */
export function placeAt(hit: Hit | null): Promise<void> {
  if (s.mesh.state !== 'ready' || bothBlocked.value) return Promise.resolve();
  if (!hit) {
    tracker.notify('info', t('place.miss'));
    return Promise.resolve();
  }
  if (s.selected != null) letGo();
  s.hit = hit;
  return replan(true);
}

/** The pocket in hand goes to `hit`: dragged over the surface, or stepped with an arrow key (null: the face ends
 *  there). Centring is off from here on, or it would pull the pocket back to the middle of the face. */
export function moveTo(hit: Hit | null): void {
  if (!hit) {
    note(t('place.miss'));
    return;
  }
  Object.assign(s, { hit, center: false });
  void replan();
}

/** The pointer starts sliding a pocket: the one in hand ('edit'), or a pocket of the list, which it takes in hand first. */
export function dragStart(mark: number | 'edit'): void {
  if (mark !== 'edit') selectStaged(mark);
  dragFrom = { hit: s.hit, plan: s.plan, planArgs: s.planArgs, center: s.center };
  s.dragging = true;
}

/** The drag is over. Released: plan the pocket where it lies, the way a click there is planned. Called off (Escape):
 *  it goes back to where the drag took it from. */
export function dragEnd(cancelled: boolean): void {
  const from = dragFrom;
  dragFrom = null;
  s.dragging = false;
  if (!cancelled) {
    void replan(true);
  } else if (from) {
    forgetPlans(from.planArgs);
    Object.assign(s, from);
  }
}

/** Delete in the 3D view: the pocket in hand goes, off the list if it was on it. */
export function removeInHand(): void {
  if (s.selected != null) removeStaged(s.selected); else letGo();
}

/** The pocket.plan arguments of the pocket in hand as the form stands; null with nothing in hand. */
function argsInHand(): PlanArgs | null {
  if (s.object == null || !s.hit) return null;
  const args = planArgs(s.object, s.hit, s.insert, { mode: s.mode, spin: s.spin, cover: s.cover, center: s.center, pocketShape: s.pocketShape, polarity: s.polarity });
  const old = s.staged.find(x => x.key === s.selected)?.args;   // an auto fridge pocket stays one while it is edited
  return args && old?.fridge ? { ...args, fridge: true, ...(old.magnet_grade ? { magnet_grade: old.magnet_grade } : {}), ...(old.fridge_surface ? { fridge_surface: old.fridge_surface } : {}) } : args;
}

/** Plan the pocket in hand again: after a click, a move, or a change of insert, mode, rotation or cover. A drag or a
 *  held arrow key never floods the plugin: one request is out at a time, a new one goes at most every LIVE_PLAN_MS,
 *  and what changed meanwhile is planned after that. `force`: plan now, even with the arguments planned last (a
 *  click, the end of a drag, new settings). */
export async function replan(force = false): Promise<void> {
  const project = s.project, args = argsInHand();
  if (!project || !args) return;
  const key = JSON.stringify(args);
  if (!force && key === planKey) return;
  if (planOut && Date.now() - planOut < PLAN_WAIT_MS) {   // its answer plans what is in hand by then
    planAgain ||= force;
    return;
  }
  const wait = force ? 0 : planSent + LIVE_PLAN_MS - Date.now();
  if (wait > 0) {
    planTimer ??= setTimeout(() => { planTimer = undefined; void replan(); }, wait);
    return;
  }
  const token = ++planToken;
  planOut = planSent = Date.now();
  s.planning = true;
  planAgain = false;
  planKey = key;
  const others = othersOf(s.staged, s.selected), said = s.note;
  let plan: Plan | null = null, error: unknown = null;
  try {
    plan = await bridge.command('pocket.plan', { job: project.job, ...args, ...(others.length ? { others } : {}), ...(s.remove.length ? { remove: s.remove } : {}) });
  } catch (e) {
    error = e;
  }
  if (token !== planToken) return;
  planOut = 0;
  s.planning = false;
  const now = argsInHand();
  const stale = planAgain || !now || JSON.stringify(now) !== key;   // the pocket moved on while Python planned
  // Under a drag every answer is shown (the preview slides on from it) and none is final: the release plans once more.
  if (s.dragging || stale) {
    if (s.dragging && plan) Object.assign(s, { plan, planArgs: args });
    if (stale) await replan(planAgain);
    return;
  }
  settle(plan, args, error, said);
}

/** A plan that stands: show it for a new pocket; a pocket of the list takes it, or goes back when it cannot be made.
 *  `said`: the note that stood when the plan was asked. Success clears that one, not one said since (an arrow key that
 *  ran into the edge of the face while this plan was out). */
function settle(plan: Plan | null, args: PlanArgs, error: unknown, said: string): void {
  const mine = s.staged.find(x => x.key === s.selected) ?? null;
  if (!plan) {   // the plugin refused the request
    notifyFailed(t('act.plan'), error);
    if (mine) {
      const stale = { ...mine, args, stale: true };
      s.staged = s.staged.map(row => row === mine ? stale : row);
      takeStaged(stale);
    } else letGo();
    return;
  }
  const what = verdict(!!mine, plan);
  if (what === 'back' && mine) {
    const reason = plan.blocked ? tMaybe(`block.${plan.blocked.code}`, plan.blocked.detail || plan.blocked.code) : '';
    takeStaged(mine);
    note(t('edit.back', { reason }));
    return;
  }
  if (s.note === said) note(null);
  Object.assign(s, { plan, planArgs: args, ...(mine ? { staged: restage(s.staged, mine.key, args, plan) } : {}) });
  if (mine?.args.fridge) void refreshFridge(mine.args.object, mine.key);   // its insert, cover or mode changed the hold of the other fridge pockets
}

/** A transient refusal must leave the row editable. A deleted preset is a confirmed invalidation. */
export async function replanStaged(): Promise<void> {
  const project = s.project;
  if (!project || s.result || applying()) return;
  let before = s.staged, kept: Staged[] = [], dropped: string[] = [];
  const token = ++replanToken;
  const going = () => token === replanToken && s.project === project && !s.result && !applying();
  s.replanning = true;
  try {
    do {
      before = s.staged; kept = []; dropped = [];
      for (const x of before) {
        if (!going()) return;
        const others = othersOf(before, x.key);
        try {
          const plan: Plan = await bridge.command('pocket.plan', { job: project.job, ...x.args, ...(others.length ? { others } : {}), ...(s.remove.length ? { remove: s.remove } : {}) });
          kept.push(plan.blocked ? { ...x, plan: { ...x.plan, blocked: plan.blocked }, stale: true } : { ...x, plan, stale: false });
        } catch (e) {
          if (!going()) return;
          if (e instanceof bridge.ReplyError && e.code === 'unknown_preset') dropped.push(insertLabel(x.plan.label, x.plan.insert));
          else {
            kept.push({ ...x, stale: true });
            notifyFailed(t('act.plan'), e);
          }
        }
      }
    } while (going() && s.staged !== before);
  } finally { if (token === replanToken) s.replanning = false; }
  if (!going()) return;
  s.staged = kept;
  if (dropped.length) tracker.notify('error', t('list.dropped', { labels: dropped.join(', ') }));
  if (s.selected != null && !kept.some(x => x.key === s.selected)) letGo();
  leavePreset();
  // The selected row and its form share one answer. Preserve any newer edit made during this round.
  const selected = kept.find(x => x.key === s.selected);
  if (selected && !s.dragging && JSON.stringify(argsInHand()) === JSON.stringify(selected.args)) {
    takeStaged(selected);
    return;
  }
  await replan(true);
}

/** Add pocket stages what the plan shows: only once that plan is the answer for where the pocket is, with no drag on
 *  and no plan out (a drop or an arrow key whose answer has not come would add the pocket where it was). */
export function canAdd(): boolean {
  const args = argsInHand();
  return !!s.plan && !s.plan.blocked && !!s.planArgs && s.selected == null && !s.dragging && !s.planning
    && !!args && JSON.stringify(args) === JSON.stringify(s.planArgs);
}

export function addStaged(): void {
  if (!canAdd() || !s.plan || !s.planArgs) return;
  const staged = stage(s.staged, s.planArgs, s.plan);
  letGo();
  Object.assign(s, { staged, result: null });
}

export async function autoFridge(count: 'auto' | number = 'auto', allObjects = false): Promise<void> {
  const project = s.project;
  if (!project || applying() || (!allObjects && s.object == null) || (s.insert.custom && !customComplete(s.insert.custom))) return;
  const obj = s.object ?? 0;
  const which = s.insert.custom ? { custom: customDims(s.insert.custom) } : s.insert.preset ? { preset: s.insert.preset } : { preset: 'magnet-disc-6x2' };
  const round = replanToken;   // settings saved or a preset deleted meanwhile: these pockets were worked out before
  const before = s.staged, remove = s.remove;
  const retained = withoutAutoFridge(before, allObjects ? project.objects.map(o => o.object) : [obj], project.objects);
  const r = await tracker.run<{ items: { args: PlanArgs; plan: Plan }[]; count: number; short: boolean;
    skipped?: { object: number; name: string; code: string; detail?: string; placed?: number }[] }>({
    key: 'auto-fridge',
    label: t('act.autoFridge'),
    cmd: 'pocket.auto_fridge',
    args: {
      job: project.job,
      object: allObjects ? 'all' : obj,
      count,
      mode: s.mode,
      spread: 0.28,
      ...which,
      ...(s.polarity ? { polarity: s.polarity } : {}),
      ...(retained.length ? { others: retained.map(x => x.args) } : {}),
      ...(remove.length ? { remove } : {}),
      ...(s.spin ? { spin: s.spin } : {}),
      ...(s.cover != null ? { cover: s.cover } : {}),
      ...(s.pocketShape ? { pocket_shape: s.pocketShape } : {}),
    },
  });
  if (!r.ok || s.project !== project || s.result || applying()) return;   // another project loaded, or applied, meanwhile: its state stays
  if (s.staged !== before || s.remove !== remove) {
    tracker.notify('info', t('list.changed'));
    return;
  }
  // A new press replaces the earlier auto pockets of the objects it placed on; pockets placed by hand stay.
  let staged = withoutAutoFridge(s.staged, r.result.items.map(i => i.args.object), project.objects);
  for (const item of r.result.items) staged = stage(staged, item.args, item.plan);
  letGo();
  Object.assign(s, { staged, result: null });
  if (r.result.short) {
    const skipped = r.result.skipped?.map(item => {
      const reason = item.placed ? t('list.fridgeFewer') : item.code === 'pocket_blocked' && item.detail
        ? tMaybe(`block.${item.detail}`, t('err.pocket_blocked')) : tMaybe(`err.${item.code}`, t('err.no_fridge_spot'));
      const name = project.objects[item.object]?.name === item.name ? targets.value.options[item.object].label : item.name;
      return t('list.forObjects', { names: name, text: reason });
    });
    tracker.notify('info', skipped?.join(' ') || t('list.fridgeFewer'), 'auto-fridge');
  }
  if (replanToken !== round) void replanStaged();   // plan them with what changed (a pocket of a deleted preset goes)
}

/** The other auto fridge pockets plan again after one of them changed or went: their hold advisory covers the group.
 *  Only their rows change (no live replan), so this cannot start another round. `except`: the row just planned. */
async function refreshFridge(object: number, except: number | null): Promise<void> {
  const project = s.project, before = s.staged;
  if (!project || s.result) return;
  const rows = before.filter(x => x.args.fridge && x.args.object === object && x.key !== except);
  if (!rows.length) return;
  const fresh = new Map<number, Staged>();
  s.moves++;
  try {
    for (const x of rows) {
      if (s.project !== project || s.staged !== before) return;
      const others = othersOf(before, x.key);
      try {
        const plan: Plan = await bridge.command('pocket.plan', { job: project.job, ...x.args, ...(others.length ? { others } : {}), ...(s.remove.length ? { remove: s.remove } : {}) });
        fresh.set(x.key, plan.blocked ? { ...x, stale: true } : { ...x, plan, stale: false });
      } catch {
        fresh.set(x.key, { ...x, stale: true, plan: { ...x.plan, warnings: [...new Set([...(x.plan.warnings ?? []), 'hold_uncertain'])] } });
      }
    }
    if (s.project === project && s.staged === before) s.staged = before.map(x => fresh.get(x.key) ?? x);
  } finally { if (s.project === project) s.moves--; }
}

export function removeStaged(key: number): void {
  const gone = s.staged.find(x => x.key === key);
  s.staged = unstage(s.staged, key);   // first: a pocket that goes is not planned into its row again
  if (key === s.selected) letGo();
  if (s.staged.some(x => x.plan.warnings?.includes('nfc_near_magnet') || x.plan.blocked?.code === 'intersects_cut')) void replanStaged();
  else if (gone?.args.fridge) void refreshFridge(gone.args.object, null);
}
export function markRemove(id: string, on: boolean): void {
  s.remove = toggle(s.remove, id, on);
  if (s.project?.existing.some(x => x.id === id && x.insert)) void replanStaged();
}

/** Apply writes the rows as they stand: not while a change to one of them is still on its way into its row (a plan
 *  out or waiting for the pocket in hand, a drag, a let-go change whose plan has not come, auto pockets on their way). */
export function settled(): boolean {
  if (s.moves || s.replans || s.replanning || s.staged.some(x => x.stale) || s.dragging || tracker.isBusy('auto-fridge')) return false;
  const x = s.staged.find(p => p.key === s.selected);
  return !x || (!s.planning && JSON.stringify(argsInHand()) === JSON.stringify(x.args));
}

function saved(op: Writing, result: ApplyResult): boolean {
  if (op.saved) return false;
  op.saved = true;
  if (writing !== op || s.project !== op.project) {
    // A user explicitly left a timed-out job. Keep its saved path apart from the active project.
    Object.assign(s, { earlier: result, earlierAt: Date.now(), earlierOpened: '' });
    if (!writing) tracker.notify('info', t('result.earlier'), 'apply');
    return false;
  }
  if (s.loading || s.loadUnknown) Object.assign(s, { earlier: result, earlierAt: Date.now(), earlierOpened: '' });
  writing = null;
  tracker.pending.delete('apply');   // an identical retry may still be waiting
  Object.assign(s, { result, applies: Math.max(s.applies + 1, Date.now()), opened: '', staged: [], remove: [], applyUnknown: false });
  letGo();
  return true;
}

async function refreshPreviews(project: Project): Promise<void> {
  s.staged = s.staged.map(x => ({ ...x, stale: true }));
  await hello();
  if (s.project !== project) return;
  await loadPresets();
  if (s.project === project) await replanStaged();
}

export async function apply(): Promise<void> {
  const project = s.project;
  if (!project || s.loading || s.loadUnknown || tracker.isBusy('apply')) return;
  if (!writing) {
    if ((!s.staged.length && !s.remove.length && !project.refresh_pauses) || !settled() || blockedKept(project.existing, s.remove).length) return;
    const pockets = s.staged.map(x => x.plan.revision ? { ...x.args, revision: x.plan.revision } : x.args);
    writing = { project, args: { job: project.job, pockets, remove: s.remove }, attempt: 0 };
  }
  const op = writing, attempt = ++op.attempt;
  const current = () => writing === op && s.project === project && op.attempt === attempt;
  const failed = (code?: string) => {
    if (!current()) return false;
    if (code === 'apply_busy') s.applyUnknown = true;
    else {
      writing = null;
      s.applyUnknown = false;
      if (code === 'stale_preview') void refreshPreviews(project);
    }
    return true;
  };
  const r = await tracker.run<ApplyResult>({ key: 'apply', label: t('act.apply'), cmd: 'project.apply',
    timeoutMs: LONG_MS, args: op.args, current, onLate: result => saved(op, result),
    onLateError: e => failed(e instanceof PluginError ? e.code : undefined) });
  if (r.ok) {
    if (saved(op, r.result) && attempt > 1) tracker.notify('info', t('result.title'), 'apply');
  } else if (r.reason === 'timeout' && current()) s.applyUnknown = true;
  else if (r.reason === 'error') failed(r.code);
}

export async function openResult(previous = false): Promise<void> {
  const result = previous ? s.earlier : s.result;
  if (!result) return;
  const r = await tracker.run<{ open: 'asked' | 'none' }>({ key: 'open', label: t('act.open'), cmd: 'project.open', args: { path: result.path } });
  if (result !== (previous ? s.earlier : s.result)) return;
  const field = previous ? 'earlierOpened' : 'opened';
  if (r.ok) s[field] = r.result.open;
  else if (r.reason === 'error') s[field] = 'none';
}

/** The bar's Load project again: pockets not applied yet are lost with the load, so it asks first. */
export async function reloadProject(): Promise<void> {
  if (tracker.isBusy('apply')) return;
  const n = s.staged.length + s.remove.length;
  if ((n || s.applyUnknown) && !(await ask({ title: t('reload.title'), text: s.applyUnknown ? t('apply.unknown') : tn('reload.text', n), yes: t('load.again'), no: t('reload.keep'), danger: true }))) return;
  await loadProject();
}
