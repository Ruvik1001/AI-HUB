/** Shared flag so chat send can speed up job polling without circular imports. */

let _busyUntil = 0;
let _onChange: (() => void) | undefined;

export function setBridgeBusyListener(fn: () => void) {
  _onChange = fn;
}

export function markBridgeBusy(ms = 90_000) {
  _busyUntil = Date.now() + ms;
  _onChange?.();
}

export function bridgeBusyUntil(): number {
  return _busyUntil;
}

export function isBridgeBusy(): boolean {
  return Date.now() < _busyUntil;
}
