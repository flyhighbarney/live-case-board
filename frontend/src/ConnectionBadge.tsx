import { useSyncExternalStore } from "react";
import type { LiveConnection } from "./connection";

const TEXT = {
  connecting: "Connecting…",
  live: "Live",
  reconnecting: "Reconnecting… updates may be out of date",
  paused: "Paused: not receiving updates",
};

export function ConnectionBadge({ connection }: { connection: LiveConnection }) {
  const state = useSyncExternalStore(connection.subscribe, connection.getState);
  return (
    <div className="connection">
      <span role="status" className={`badge ${state}`}>
        {TEXT[state]}
      </span>
      <button type="button" onClick={() => connection.setPaused(state !== "paused")}>
        {state === "paused" ? "Resume live updates" : "Pause live updates"}
      </button>
    </div>
  );
}
