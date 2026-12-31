import { afterEach, expect, test, vi } from "vitest";
import { createLiveConnection } from "./connection";

afterEach(() => vi.unstubAllGlobals());

/** A WebSocket to a server that is down: every attempt closes at once. */
let attempts = 0;
class DownSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  readyState = 0;
  onclose: ((event: object) => void) | null = null;
  constructor() {
    attempts++;
    setTimeout(() => this.onclose?.({ code: 1006, reason: "down" }), 1);
  }
  close() {}
  send() {}
}

test("pausing while the server is down stops the retries until resumed", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", DownSocket);
  const connection = createLiveConnection("ws://test");
  const stop = connection.client.subscribe(
    { query: "subscription { caseEvents { kind } }" },
    { next: () => {}, error: () => {}, complete: () => {} },
  );
  await vi.advanceTimersByTimeAsync(100);
  expect(connection.getState()).toBe("reconnecting");

  connection.setPaused(true); // pressed while a retry delay is already running
  const before = attempts;
  await vi.advanceTimersByTimeAsync(60_000);
  expect(attempts).toBe(before);
  expect(connection.getState()).toBe("paused");

  connection.setPaused(false);
  await vi.advanceTimersByTimeAsync(100);
  expect(attempts).toBeGreaterThan(before);
  stop();
  vi.useRealTimers();
});
