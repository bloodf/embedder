// Shapes of the plugin's replies (src/embedder/plugin.py, session.py). Python is the single source of geometry truth.
export type Kind = 'magnet' | 'nfc' | 'nut';
export type Shape = 'disc' | 'block';
export type Mode = 'open' | 'embedded';
export type Polarity = 'N' | 'S';
/** The pocket's outline, picked by the user; without a pick the insert's own (pocket.default_shape). */
export type PocketShape = 'circle' | 'hexagon' | 'square' | 'rectangle';

export interface Preset {
  id: string;
  name: string;
  kind: Kind;
  shape: Shape;
  d?: number;
  l?: number;
  w?: number;
  t: number;
  builtin: boolean;
}
export type StoredInsert = Preset | { id: 'legacy'; name: string; kind: 'unknown'; builtin: false };

export type MagnetGrade = 'N35' | 'N42' | 'N52' | 'ferrite';
export type FridgeSurface = 'steel' | 'stainless' | 'board';

export interface Settings {
  ui_language: 'auto' | 'en' | 'pt-BR' | 'es' | 'de' | 'zh-CN' | 'pl' | 'ru';
  xy_clearance: number;
  z_clearance: number;
  cover_magnet: number;
  cover_nfc: number;
  magnet_grade: MagnetGrade;
  fridge_surface: FridgeSurface;
  user_presets: Preset[];
  pocket_shapes: Record<string, PocketShape>;   // preset id -> the shape picked for it
}
export interface Hello { version: string; settings: Settings }

export interface PartInfo {
  part: number;
  id: string;
  name: string;
  subtype: string;
  embedder: boolean;
  vertices: number;
  triangles: number;
  pos_bytes: number;
  idx_bytes: number;
  pos_chunks: number;
  idx_chunks: number;
}

export interface ObjectInfo {
  object: number;
  id: string;
  name: string;
  item: number;
  instance: number;
  cut: boolean;
  embedded_block: string | null;
  blocked_for_both?: 'invalid_transform' | 'instances_differ' | null;
  parts: PartInfo[];
}

export interface Project {
  job: string;
  name: string;
  plate: number;
  plates: number;
  config_source: string;
  chunk_bytes: number;
  settings: { layer_height: number | null; first_layer_height: number | null; pause_gcode: boolean; print_sequence: string; raft_layers: number };
  blocks: string[];
  objects: ObjectInfo[];
  existing: Existing[];
  refresh_pauses?: boolean;
  pauses: { top_z: number; type: string; extra: string; embedder: boolean }[];
}

/** An Embedder pocket an earlier Apply left in the project. `block`: why an embedded one can no longer get its pause
 *  (a block.<code>); Apply refuses until it is marked for removal. */
export interface Placement extends Schedule {
  id: string;
  object_id: string;
  object?: number;
  object_name?: string;
  instance?: number;
  point?: [number, number, number];
  label: string;
}
export interface Existing extends Placement { name: string; block: string | null }

export interface Custom { kind: Kind; shape: Shape; d: number; l: number; w: number; t: number }

/** One pocket.plan / project.apply pocket, without the job id. */
export interface PlanArgs {
  object: number;
  part: number;
  tri: number;
  point: [number, number, number];
  preset?: string;
  custom?: Record<string, unknown>;
  mode: Mode;
  spin?: number;
  cover?: number;
  center?: boolean;
  pocket_shape?: PocketShape;
  polarity?: Polarity;
  fridge?: true;              // placed by auto fridge: Python re-checks its hold advisory when it plans or applies
  magnet_grade?: MagnetGrade;   // auto fridge's own grade and surface, when the request named them
  fridge_surface?: FridgeSurface;
}

export interface Schedule {
  mode: Mode;
  insert?: StoredInsert;
  target_z?: number | null;
  suppressed?: string | null;
  pause_z?: number | null;
  copies?: number;
  label?: string;
  kind?: Kind | 'unknown';
  polarity?: Polarity;
  warnings?: string[];
}

export interface Plan extends Schedule {
  revision?: string;
  kind?: Kind;
  instances?: { object: number; matrix: number[] }[];
  face?: string;
  shape?: string;           // circle | hexagon | square | rectangle | slot
  size?: number[];          // the fit: what holds the insert
  outer?: number[];         // (x, y) with the corners or vents
  depth?: number;   // actual recess, excluding the open cutter's overshoot
  transform?: number[];
  floor?: number | null;
  top?: number | null;
  cover?: number | null;
  preview: { positions: number[]; indices: number[] } | null;
  point?: [number, number, number];   // where it was planned: the face's middle under center
  blocked: { code: string; detail: string } | null;
}

export interface Staged { key: number; args: PlanArgs; plan: Plan; stale?: boolean }

export interface ApplyResult {
  path: string;
  name: string;
  pockets: number;
  removed: number;
  /** `extra` is the comment written into the G-code (English); `items` is the same as data, for the page to word. */
  placements?: Placement[];
  pauses: { top_z: number; extra: string; items: { label: string; insert?: StoredInsert; polarity: Polarity | null; n: number }[] }[];
  warnings: string[];
  pruned: number;            // older copies deleted from the plugin folder after this apply
}

export interface CopiesStatus { count: number; bytes: number; kept: number; confirmation?: string; review?: string[] }
export interface CopiesCleared extends CopiesStatus { removed: number; freed: number; failed: number }
