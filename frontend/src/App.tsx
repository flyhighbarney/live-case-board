import { useState, useSyncExternalStore } from "react";
import { Board } from "./Board";
import { CasePage } from "./CasePage";
import { ConnectionBadge } from "./ConnectionBadge";
import type { LiveConnection } from "./connection";

function onHashChange(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export function App({ connection }: { connection: LiveConnection }) {
  const hash = useSyncExternalStore(onHashChange, () => location.hash);
  const caseId = hash.match(/^#\/case\/(\d+)$/)?.[1];
  // There is no login. The name is only a label written into the history.
  const [name, setName] = useState("Agent");

  return (
    <main>
      <header>
        <h1>Live case board</h1>
        <label>
          Your name{" "}
          <input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
        </label>
        <ConnectionBadge connection={connection} />
      </header>
      {caseId ? <CasePage key={caseId} id={caseId} actor={name} /> : <Board actor={name} />}
    </main>
  );
}
