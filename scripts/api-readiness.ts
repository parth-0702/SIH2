export async function waitForApi(
  apiTarget: string,
  timeoutMs = 180_000,
  intervalMs = 500,
) {
  const endpoint = new URL('/healthz', apiTarget);
  const deadline = Date.now() + timeoutMs;

  while (Date.now() < deadline) {
    try {
      const response = await fetch(endpoint, {
        signal: AbortSignal.timeout(Math.min(2_000, deadline - Date.now())),
      });
      if (response.ok) {
        const data = await response.json();
        if (data.status === 'ok' && data.service === 'netrascreen-backend') return;
      } else {
        await response.body?.cancel();
      }
    } catch {
      // Flask may still be initializing or accepting its first connections.
    }
    await new Promise<void>(resolve =>
      setTimeout(resolve, Math.min(intervalMs, Math.max(0, deadline - Date.now()))),
    );
  }

  throw new Error(`Backend did not become ready at ${endpoint} within ${timeoutMs / 1000}s. Check the API startup logs.`);
}
