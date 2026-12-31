import { CombinedGraphQLErrors } from "@apollo/client/errors";
import { useApolloClient, useMutation, useQuery, useSubscription } from "@apollo/client/react";
import { useState, type FormEvent } from "react";
import {
  AddNoteDocument,
  AssignCaseDocument,
  CaseEventsDocument,
  CasePageDocument,
  ChangeStatusDocument,
  type CaseDetailFragment,
  type Status,
} from "./gql";
import { label, STATUSES } from "./labels";

export function CasePage({ id, actor }: { id: string; actor: string }) {
  const client = useApolloClient();
  const { data, error, refetch } = useQuery(CasePageDocument, {
    variables: { id },
    fetchPolicy: "cache-and-network",
  });

  useSubscription(CaseEventsDocument, {
    variables: { id },
    onData: ({ data: result }) => {
      if (result.data?.caseEvents.kind === "SYNC") void client.refetchQueries({ include: "active" });
    },
  });

  const found = data?.case;
  return (
    <>
      <p>
        <a href="#/">← Back to board</a>
      </p>
      {error && <p role="alert">{error.message}</p>}
      {!found && !error && <p>Loading…</p>}
      {found && <CaseView item={found} actor={actor} onConflict={() => void refetch()} />}
    </>
  );
}

/** An edit the user has started: the new value and the version it is based on. */
type Draft<T> = { value: T; version: number } | null;

function CaseView({ item, actor, onConflict }: { item: CaseDetailFragment; actor: string; onConflict: () => void }) {
  const [status, setStatus] = useState<Draft<Status>>(null);
  const [assignee, setAssignee] = useState<Draft<string>>(null);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [changeStatus] = useMutation(ChangeStatusDocument);
  const [assignCase] = useMutation(AssignCaseDocument);
  const [addNote] = useMutation(AddNoteDocument);

  const stale = [status, assignee].some((draft) => draft && draft.version !== item.version);

  function discard() {
    setStatus(null);
    setAssignee(null);
    setProblem("");
  }

  async function run(action: () => Promise<unknown>, done: () => void) {
    setProblem("");
    try {
      await action();
      done();
    } catch (failure) {
      const conflict =
        CombinedGraphQLErrors.is(failure) &&
        failure.errors.some((e) => e.extensions?.code === "CONFLICT");
      setProblem(failure instanceof Error ? failure.message : String(failure));
      if (conflict) {
        // Drop the stale edit and show what is saved now.
        setStatus(null);
        setAssignee(null);
        onConflict();
      }
    }
  }

  // A successful save moves the version on; keep any other draft current with
  // it, since that change was this user's own.
  const rebase = <T,>(draft: Draft<T>, savedFrom: number): Draft<T> =>
    draft && draft.version === savedFrom ? { ...draft, version: savedFrom + 1 } : draft;

  function saveStatus(event: FormEvent) {
    event.preventDefault();
    if (!status) return;
    const { value, version } = status;
    void run(
      () => changeStatus({ variables: { id: item.id, status: value, expectedVersion: version, actor } }),
      () => {
        setStatus(null);
        setAssignee((draft) => rebase(draft, version));
      },
    );
  }

  function saveAssignee(event: FormEvent) {
    event.preventDefault();
    if (!assignee) return;
    const { value, version } = assignee;
    void run(
      () => assignCase({ variables: { id: item.id, assignee: value || null, expectedVersion: version, actor } }),
      () => {
        setAssignee(null);
        setStatus((draft) => rebase(draft, version));
      },
    );
  }

  function saveNote(event: FormEvent) {
    event.preventDefault();
    void run(
      () => addNote({ variables: { id: item.id, body: note, actor } }),
      () => setNote(""),
    );
  }

  return (
    <article>
      <h2>{item.title}</h2>
      <p>
        {item.customer} · {label(item.priority)} priority · version {item.version}
      </p>
      {item.description && <p>{item.description}</p>}

      {stale && (
        <p className="warning">
          This case changed while you were editing. Saving now will be refused.{" "}
          <button type="button" onClick={discard}>Discard my edit</button>
        </p>
      )}
      {problem && <p role="alert">{problem}</p>}

      <form className="toolbar" onSubmit={saveStatus}>
        <label>
          Status{" "}
          <select
            value={status?.value ?? item.status}
            onChange={(e) =>
              setStatus({ value: e.target.value as Status, version: status?.version ?? item.version })
            }
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>{label(s)}</option>
            ))}
          </select>
        </label>
        <button disabled={!status || status.value === item.status && !stale}>Save status</button>
      </form>

      <form className="toolbar" onSubmit={saveAssignee}>
        <label>
          Assignee{" "}
          <input
            maxLength={60}
            placeholder="Unassigned"
            value={assignee?.value ?? item.assignee ?? ""}
            onChange={(e) => setAssignee({ value: e.target.value, version: assignee?.version ?? item.version })}
          />
        </label>
        <button disabled={!assignee}>Save assignee</button>
      </form>

      <form className="toolbar" onSubmit={saveNote}>
        <input aria-label="Note" placeholder="Add a note" maxLength={2000} required
          value={note} onChange={(e) => setNote(e.target.value)} />
        <button>Add note</button>
      </form>

      <h3>History</h3>
      <ul>
        {item.history.map((entry) => (
          <li key={entry.id}>
            <time dateTime={entry.at}>{new Date(entry.at).toLocaleString()}</time> · {entry.actor}:{" "}
            {entry.detail}
          </li>
        ))}
      </ul>
    </article>
  );
}
