/* tslint:disable */
/* eslint-disable */

export class Simulator {
    free(): void;
    [Symbol.dispose](): void;
    load_wells_json(wells_json: string): void;
    constructor();
    reset(): void;
    set_source(index: number): void;
    set_target(index: number): void;
    set_transfer_ul(volume_ul: number): void;
    state_json(): string;
    status(): string;
    transfer(): string;
}

export type InitInput = RequestInfo | URL | Response | BufferSource | WebAssembly.Module;

export interface InitOutput {
    readonly memory: WebAssembly.Memory;
    readonly __wbg_simulator_free: (a: number, b: number) => void;
    readonly simulator_load_wells_json: (a: number, b: number, c: number) => [number, number];
    readonly simulator_new: () => number;
    readonly simulator_reset: (a: number) => void;
    readonly simulator_set_source: (a: number, b: number) => [number, number];
    readonly simulator_set_target: (a: number, b: number) => [number, number];
    readonly simulator_set_transfer_ul: (a: number, b: number) => [number, number];
    readonly simulator_state_json: (a: number) => [number, number];
    readonly simulator_status: (a: number) => [number, number];
    readonly simulator_transfer: (a: number) => [number, number, number, number];
    readonly __wbindgen_externrefs: WebAssembly.Table;
    readonly __wbindgen_malloc: (a: number, b: number) => number;
    readonly __wbindgen_realloc: (a: number, b: number, c: number, d: number) => number;
    readonly __externref_table_dealloc: (a: number) => void;
    readonly __wbindgen_free: (a: number, b: number, c: number) => void;
    readonly __wbindgen_start: () => void;
}

export type SyncInitInput = BufferSource | WebAssembly.Module;

/**
 * Instantiates the given `module`, which can either be bytes or
 * a precompiled `WebAssembly.Module`.
 *
 * @param {{ module: SyncInitInput }} module - Passing `SyncInitInput` directly is deprecated.
 *
 * @returns {InitOutput}
 */
export function initSync(module: { module: SyncInitInput } | SyncInitInput): InitOutput;

/**
 * If `module_or_path` is {RequestInfo} or {URL}, makes a request and
 * for everything else, calls `WebAssembly.instantiate` directly.
 *
 * @param {{ module_or_path: InitInput | Promise<InitInput> }} module_or_path - Passing `InitInput` directly is deprecated.
 *
 * @returns {Promise<InitOutput>}
 */
export default function __wbg_init (module_or_path?: { module_or_path: InitInput | Promise<InitInput> } | InitInput | Promise<InitInput>): Promise<InitOutput>;
