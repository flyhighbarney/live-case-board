// The WebSocket used for subscriptions, and what the UI knows about it.
import { createClient } from "graphql-ws";

export type ConnectionState = "connecting" | "live" | "reconnecting" | "paused";

export function createLiveConnection(url: string) {
  let state: ConnectionState = "connecting";
  let paused = false;
  let resume: () => void = () => {};
  let pongTimer: ReturnType<typeof setTimeout> | undefined;
  const listeners = new Set<() => void>();

  function setState(next: ConnectionState) {
    state = next;
    listeners.forEach((listener) => listener());
  }

  const client = createClient({
    url,
    retryAttempts: Infinity,
    shouldRetry: () => true,
    // Wait 0.5s, 1s, 2s, 4s, then every 5s. While paused, wait for resume.
    retryWait: async (retries) => {
      if (!paused) await new Promise((done) => setTimeout(done, Math.min(500 * 2 ** retries, 5000)));
      // Checked after the delay too: Pause may be pressed while we are waiting.
      while (paused) await new Promise<void>((done) => (resume = done));
    },
    // Moving between pages swaps subscriptions; keep the socket open meanwhile.
    lazyCloseTimeout: 1_000,
    // A dead network does not always close the socket, so ping it.
    keepAlive: 10_000,
    on: {
      connected: () => setState("live"),
      closed: () => {
        clearTimeout(pongTimer);
        setState(paused ? "paused" : "reconnecting");
      },
      ping: (received) => {
        if (!received) pongTimer = setTimeout(() => client.terminate(), 5_000);
      },
      pong: (received) => {
        if (received) clearTimeout(pongTimer);
      },
    },
  });

  return {
    client,
    getState: () => state,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    // Lets you see reconnect and catch-up without stopping the server.
    setPaused(next: boolean) {
      paused = next;
      if (next) {
        client.terminate();
        setState("paused");
      } else {
        setState("reconnecting");
        resume();
      }
    },
  };
}

export type LiveConnection = ReturnType<typeof createLiveConnection>;
