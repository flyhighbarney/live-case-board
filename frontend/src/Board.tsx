import { useApolloClient, useMutation, useQuery, useSubscription } from "@apollo/client/react";
import { useState, type FormEvent } from "react";
import { BoardDocument, BoardEventsDocument, CreateCaseDocument, type Priority } from "./gql";
import { label, STATUSES } from "./labels";

export function Board({ actor }: { actor: string }) {
  const client = useApolloClient();
  const [search, setSearch] = useState("");
  const [assignee, setAssignee] = useState("");
  const filtered = Boolean(search.trim() || assignee.trim());
  const { data, previousData, error, refetch } = useQuery(BoardDocument, {
    variables: { search: search || null, assignee: assignee || null },
    fetchPolicy: "cache-and-network",
  });

  useSubscription(BoardEventsDocument, {
    onData: ({ data: result }) => {
      const kind = result.data?.caseEvents.kind;
      // SYNC: we may have missed changes (first connect, reconnect, or fell behind).
      if (kind === "SYNC") void client.refetchQueries({ include: "active" });
      // A changed case is already updated in the cache. A new case, or a change
      // that may move a case in or out of a filter, needs the list again.
      else if (kind === "CREATED" || filtered) void refetch();
    },
  });

  const cases = (data ?? previousData)?.cases;

  return (
    <>
      <div className="toolbar">
        <input aria-label="Search" placeholder="Search title or customer" maxLength={100}
          value={search} onChange={(e) => setSearch(e.target.value)} />
        <input aria-label="Assignee filter" placeholder="Assignee (exact name)" maxLength={60}
          value={assignee} onChange={(e) => setAssignee(e.target.value)} />
      </div>
      <NewCaseForm actor={actor} />
      {error && <p role="alert">Could not load cases: {error.message}</p>}
      {!cases && !error && <p>Loading…</p>}
      {cases && (
        <div className="board">
          {STATUSES.map((status) => {
            const inColumn = cases.filter((c) => c.status === status);
            return (
              <section key={status} aria-label={label(status)}>
                <h2>
                  {label(status)} <small>{inColumn.length}</small>
                </h2>
                {inColumn.map((c) => (
                  <a key={c.id} className="card" href={`#/case/${c.id}`}>
                    <strong>{c.title}</strong>
                    <span>{c.customer}</span>
                    <span className="meta">
                      {label(c.priority)} priority · {c.assignee ?? "Unassigned"}
                    </span>
                  </a>
                ))}
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}

function NewCaseForm({ actor }: { actor: string }) {
  const [title, setTitle] = useState("");
  const [customer, setCustomer] = useState("");
  const [priority, setPriority] = useState<Priority>("MEDIUM");
  const [create, { loading, error }] = useMutation(CreateCaseDocument);

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await create({ variables: { input: { title, customer, priority }, actor } });
      setTitle("");
      setCustomer("");
    } catch {
      // Shown below from `error`.
    }
  }

  return (
    <form className="toolbar" onSubmit={submit} aria-label="New case">
      <input aria-label="Title" placeholder="New case title" maxLength={120} required
        value={title} onChange={(e) => setTitle(e.target.value)} />
      <input aria-label="Customer" placeholder="Customer" maxLength={80} required
        value={customer} onChange={(e) => setCustomer(e.target.value)} />
      <select aria-label="Priority" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
        <option value="LOW">Low</option>
        <option value="MEDIUM">Medium</option>
        <option value="HIGH">High</option>
      </select>
      <button disabled={loading}>Create case</button>
      {error && <span role="alert">{error.message}</span>}
    </form>
  );
}
