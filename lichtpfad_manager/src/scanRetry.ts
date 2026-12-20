interface ScanStatus {
  revision: number;
  busy: boolean | number;
  retry: boolean | number;
}
export function canRetry(scan: ScanStatus) {
  return (
    Number.isInteger(scan?.revision) &&
    scan.revision > 0 &&
    scan.revision <= 0xffffffff &&
    (scan.busy === 0 || scan.busy === false) &&
    (scan.retry === 1 || scan.retry === true)
  );
}
export async function retryMissing(
  p: { base: string; request: (path: string, body?: unknown) => Promise<any> },
  t: (key: string) => string,
  current?: ScanStatus,
) {
  const state = current ?? (await p.request(p.base + "groups"));
  if (!canRetry(state)) return t("retryBlocked");
  const { revision } = state;
  const result = await p.request(p.base + "scan/retry", { revision });
  if (result.submitted !== true || result.revision !== revision) throw Error();
  return t("retryStarted");
}
