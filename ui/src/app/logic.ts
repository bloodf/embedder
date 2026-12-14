// Pure rules of the Embed panel (no Vue, no bridge), unit-tested in tests/unit/logic.test.ts.
import type { Custom, Existing, Kind, Mode, ObjectInfo, Plan, PlanArgs, PocketShape, Polarity, Preset, Schedule, Shape, Staged } from './types.ts';
import type { Hit } from '../core/pick.ts';

export interface InsertChoice { preset: string | null; custom: Custom | null }
export interface Options { mode: Mode; spin: number | null; cover: number | null; center?: boolean; pocketShape?: PocketShape | null; polarity?: Polarity | null }

export const POCKET_SHAPES: readonly PocketShape[] = ['circle', 'hexagon', 'square', 'rectangle'];

/** The pocket an insert gets without a pick, as pocket.default_shape: a disc a hexagon, a block a rectangle. */
export function defaultPocketShape(shape: Shape): PocketShape {
  return shape === 'disc' ? 'hexagon' : 'rectangle';
}

/** The shape picked for a preset before (Settings.pocket_shapes), or null for the insert's default. */
export function rememberedShape(saved: Record<string, PocketShape> | undefined, preset: string | null): PocketShape | null {
  const v = preset ? saved?.[preset] : undefined;
  return v && POCKET_SHAPES.includes(v) ? v : null;
}

export function customDims(c: Custom): Record<string, unknown> {
  return c.shape === 'disc' ? { kind: c.kind, shape: c.shape, d: c.d, t: c.t } : { kind: c.kind, shape: c.shape, l: c.l, w: c.w, t: c.t };
}

/** A size of one's own with every field it uses filled in (a field cleared while typing is null). */
export const customComplete = (c: Custom): boolean => Object.values(customDims(c)).every(v => v != null);

/** The pocket.plan arguments (without job) for a hit, an insert and the options; null without an insert, or with a
 *  size of one's own missing a field. */
export function planArgs(object: number, hit: Hit, insert: InsertChoice, o: Options): PlanArgs | null {
  const base: PlanArgs = { object, part: hit.part, tri: hit.tri, point: hit.point, mode: o.mode };
  if (insert.custom && !customComplete(insert.custom)) return null;
  const which = insert.custom ? { custom: customDims(insert.custom) } : insert.preset ? { preset: insert.preset } : null;
  if (!which) return null;
  return { ...base, ...which, ...(o.spin ? { spin: o.spin } : {}), ...(o.cover != null ? { cover: o.cover } : {}), ...(o.center ? { center: true } : {}),
    ...(o.pocketShape ? { pocket_shape: o.pocketShape } : {}), ...(o.polarity ? { polarity: o.polarity } : {}) };
}

/** Why Embedded is not offered: the object's block first, then one that holds for the whole plate, then the last plan's. */
export function embeddedBlock(obj: ObjectInfo | null, plan: Plan | null, plate: readonly string[] = []): string | null {
  if (obj?.embedded_block) return obj.embedded_block;
  if (plate.length) return plate[0];
  return plan?.blocked && plan.mode === 'embedded' ? plan.blocked.code : null;
}

export interface PauseGroup { z: number; items: { label: string; insert?: Schedule['insert']; polarity?: Polarity; n: number }[] }

/** A label is display text. Custom sizes can share an id and different presets can share a name. */
export function insertKey(p: Pick<Schedule, 'insert' | 'kind' | 'label'>): string {
  const v = p.insert;
  return v && v.kind !== 'unknown' ? JSON.stringify([v.id, v.kind, v.shape, v.d, v.l, v.w, v.t, v.name]) : JSON.stringify([p.kind, p.label]);
}

/** Staged embedded pockets grouped by pause height, lowest first: "Pauses at Z 5.40 mm: insert 2 x 6x3 magnet (N up)".
 *  An object that does not print (copies 0) gets no pause, as Apply writes none for it. */
export function hasPause(p: Schedule): boolean {
  return p.mode === 'embedded' && p.pause_z != null && (p.copies ?? 1) > 0 && !p.suppressed
    && !p.warnings?.some(w => w === 'existing_gcode_at_layer' || w === 'pause_will_not_run');
}

function scheduled(staged: readonly Staged[], kept: readonly Existing[]): Schedule[] {
  return [...staged.filter(x => !x.stale).map(x => x.plan), ...kept.filter(x => !x.block && x.copies != null)];
}

export function pauseSummary(staged: readonly Staged[], kept: readonly Existing[] = []): PauseGroup[] {
  const groups = new Map<number, Map<string, PauseGroup['items'][number]>>();
  for (const p of scheduled(staged, kept)) {
    const z = p.pause_z, n = p.copies ?? 1;
    if (z == null || !hasPause(p)) continue;
    const key = Math.round(z * 1e6) / 1e6, label = p.label ?? '?', polarity = p.polarity;
    const items = groups.get(key) ?? new Map<string, PauseGroup['items'][number]>();
    const id = insertKey(p) + (polarity ?? '');
    items.set(id, { label, ...(p.insert ? { insert: p.insert } : {}), ...(polarity ? { polarity } : {}), n: (items.get(id)?.n ?? 0) + n });
    groups.set(key, items);
  }
  return [...groups.entries()].sort((a, b) => a[0] - b[0]).map(([z, items]) => ({ z, items: [...items.values()] }));
}

export interface InsertCount { label: string; kind: Kind | 'unknown'; insert?: Schedule['insert']; n: number }

const KIND_ORDER = { magnet: 0, nfc: 1, nut: 2, unknown: 3 };

/** Every insert the staged pockets need (open ones too, once per printed copy of the object): magnets, NFC, nuts. */
export function insertsNeeded(staged: readonly Staged[], kept: readonly Existing[] = []): InsertCount[] {
  const counts = new Map<string, InsertCount>();
  for (const p of scheduled(staged, kept)) {
    const label = p.label ?? '?', kind = p.insert?.kind ?? p.kind ?? 'magnet', key = insertKey(p), n = p.copies ?? 1;
    if (n <= 0) continue;
    counts.set(key, { label, kind, ...(p.insert ? { insert: p.insert } : {}), n: (counts.get(key)?.n ?? 0) + n });
  }
  return [...counts.values()].sort((a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind] || a.label.localeCompare(b.label));
}

/** Auto fridge's hold advisories: one verdict for all the fridge pockets of an object, so each is said once for the
 *  object and never once per pocket. */
export const HOLD_WARNINGS: readonly string[] = ['hold_uncertain', 'weak_magnet_hold', 'excessive_magnet_hold'];

export interface SharedWarning { code: string; objects: number[] }

/** The hold advisories the staged pockets carry: each code once, with the objects it is about, in list order. */
export function sharedWarnings(staged: readonly Staged[]): SharedWarning[] {
  const out = new Map<string, number[]>();
  for (const x of staged) {
    for (const code of x.plan.warnings ?? []) {
      if (!HOLD_WARNINGS.includes(code)) continue;
      const objects = out.get(code) ?? [];
      if (!objects.includes(x.args.object)) objects.push(x.args.object);
      out.set(code, objects);
    }
  }
  return [...out.entries()].map(([code, objects]) => ({ code, objects }));
}

/** A pocket's own warnings (a thin cover, an NFC tag near a magnet): all but the hold advisories. */
export function ownWarnings(plan: Plan): string[] {
  return (plan.warnings ?? []).filter(w => !HOLD_WARNINGS.includes(w));
}

export type KindPreview = NonNullable<Plan['preview']> & { kind: Kind; key: number; base: Hit; n: number; shared?: boolean };

function transformed(points: number[], matrix: number[]): number[] {
  const out = [];
  for (let i = 0; i < points.length; i += 3) {
    for (let a = 0; a < 12; a += 4) {
      out.push(matrix[a] * points[i] + matrix[a + 1] * points[i + 1] + matrix[a + 2] * points[i + 2] + matrix[a + 3]);
    }
  }
  return out;
}

/** Previews of the staged pockets on one object (the viewer shows one object at a time), each with the insert kind
 *  that colours it, its key in the list, its number there (1, 2, …: the row and the pocket in the view carry the same)
 *  and the face it was planned on. `except`: the pocket in hand, drawn apart. */
export function previewsFor(staged: readonly Staged[], object: number | null, except: number | null = null): KindPreview[] {
  return staged.flatMap<KindPreview>((x, i) => {
    if (x.key === except || !x.plan.preview || x.stale) return [];
    const preview = { ...x.plan.preview, kind: x.plan.kind ?? 'magnet', key: x.key, base: hitOf(x.args), n: i + 1 };
    if (x.args.object === object) return [preview];
    const m = x.plan.instances?.find(v => v.object === object)?.matrix;
    if (!m) return [];
    return [{ ...preview, shared: true, positions: transformed(preview.positions, m),
      base: { ...preview.base, point: transformed(preview.base.point, m) as Hit['point'] } }];
  });
}

// ---- a pocket of the list taken in hand: the form shows it, and a change plans it again in its place

export const hitOf = (a: PlanArgs): Hit => ({ part: a.part, tri: a.tri, point: a.point });

/** The form values a pocket was planned with; planArgs() of them gives the same arguments back. `preset`: where the
 *  preset list stays while a custom size is shown. */
export function formOf(a: PlanArgs, preset: string | null): Required<Options> & { insert: InsertChoice } {
  const insert: InsertChoice = a.custom ? { preset, custom: { d: 6, l: 10, w: 5, ...a.custom } as Custom } : { preset: a.preset ?? null, custom: null };
  return { insert, mode: a.mode, spin: a.spin ?? null, cover: a.cover ?? null, center: !!a.center, pocketShape: a.pocket_shape ?? null, polarity: a.polarity ?? null };
}

/** The list with one pocket planned anew, in its place. */
export function restage(list: readonly Staged[], key: number, args: PlanArgs, plan: Plan): Staged[] {
  return list.map(x => (x.key === key ? { key, args, plan } : x));
}

/** The pockets that go along with a plan for the NFC-near-magnet check: all of the list but the one being planned. */
export function othersOf(list: readonly Staged[], key: number | null): PlanArgs[] {
  return list.filter(x => x.key !== key).map(x => x.args);
}

/** What a finished plan means. A new pocket shows it as it is, blocked or not, as after a click. A pocket of the list
 *  takes it, unless it is blocked: the list only holds pockets Apply can write, so that pocket goes back. */
export function verdict(listed: boolean, plan: Plan): 'show' | 'take' | 'back' {
  return !listed ? 'show' : plan.blocked ? 'back' : 'take';
}

/** A turn of `by` degrees on top of `spin`, round after a full turn; null for no turn (the empty field). */
export function turn(spin: number | null, by: number): number | null {
  return ((spin ?? 0) + by) % 360 || null;
}

/** The bounding size (x, y, z in mm) of meshes in the plate frame; null without vertices. */
export function sizeOf(parts: readonly { positions: ArrayLike<number> }[]): [number, number, number] | null {
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (const p of parts) {
    for (let i = 0; i + 2 < p.positions.length; i += 3) {
      for (let a = 0; a < 3; a++) {
        const v = p.positions[i + a];
        if (v < min[a]) min[a] = v;
        if (v > max[a]) max[a] = v;
      }
    }
  }
  return max[0] >= min[0] ? [max[0] - min[0], max[1] - min[1], max[2] - min[2]] : null;
}

/** A message split after its first sentence or colon, so a banner can set the lead apart: ["Apply failed:", "the reason"].
 *  Chinese ends a sentence with full-width 。：！？ and no space after it. */
export function splitLead(text: string): [string, string] {
  const m = /^(.+?(?:[.:!?…](?=\s)|[。：！？]))\s*(\S.*)$/s.exec(text);
  return m ? [m[1], m[2]] : [text, ''];
}

export interface PresetGroup { key: 'magnet' | 'nfc' | 'nut' | 'mine'; items: Preset[] }

/** Built-ins split into magnets, NFC and nuts, the user's own presets last; empty groups dropped. */
export function groupPresets(builtin: readonly Preset[], user: readonly Preset[]): PresetGroup[] {
  return ([
    { key: 'magnet', items: builtin.filter(p => p.kind === 'magnet') },
    { key: 'nfc', items: builtin.filter(p => p.kind === 'nfc') },
    { key: 'nut', items: builtin.filter(p => p.kind === 'nut') },
    { key: 'mine', items: [...user] },
  ] as PresetGroup[]).filter(g => g.items.length);
}

export function stage(list: readonly Staged[], args: PlanArgs, plan: Plan): Staged[] {
  const key = list.reduce((m, s) => Math.max(m, s.key), 0) + 1;
  return [...list, { key, args, plan }];
}

export function unstage(list: readonly Staged[], key: number): Staged[] {
  return list.filter(s => s.key !== key);
}

export function toggle(list: readonly string[], id: string, on: boolean): string[] {
  const rest = list.filter(x => x !== id);
  return on ? [...rest, id] : rest;
}

/** Kept embedded pockets whose pause can no longer be written and that are not marked for removal: Apply waits for them. */
export function blockedKept(existing: readonly Existing[] | undefined, remove: readonly string[]): Existing[] {
  return (existing ?? []).filter(x => x.block && !remove.includes(x.id));
}

/** The staged list without the earlier auto fridge pockets on the objects of `placed` (entry indexes); pockets placed
 *  by hand stay. Matched by object id: a copy of an object is an entry of its own, and its pockets cut every copy. */
export function withoutAutoFridge(list: readonly Staged[], placed: readonly number[], objects: readonly { id: string }[]): Staged[] {
  const ids = new Set(placed.map(i => objects[i]?.id));
  return list.filter(x => !(x.args.fridge && ids.has(objects[x.args.object]?.id)));
}

/** What the form's insert is: its own size's kind, else its preset's, else a magnet (auto fridge's default 6x2). */
export function insertKindOf(insert: InsertChoice, presets: readonly Preset[]): Kind {
  return insert.custom?.kind ?? presets.find(p => p.id === insert.preset)?.kind ?? 'magnet';
}
