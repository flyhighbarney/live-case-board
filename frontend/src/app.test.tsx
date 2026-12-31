import { MockedProvider, type MockedProviderProps } from "@apollo/client/testing/react";
import { MockLink, MockSubscriptionLink } from "@apollo/client/testing";
import { ApolloClient, ApolloLink, InMemoryCache } from "@apollo/client";
import { ApolloProvider } from "@apollo/client/react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { GraphQLError, OperationTypeNode } from "graphql";
import { afterEach, expect, test, vi } from "vitest";
import { Board } from "./Board";
import { CasePage } from "./CasePage";
import { ConnectionBadge } from "./ConnectionBadge";
import type { ConnectionState } from "./connection";
import { BoardDocument, CasePageDocument, ChangeStatusDocument } from "./gql";

afterEach(cleanup);

const summary = (over: object = {}) => ({
  __typename: "Case" as const,
  id: "1",
  title: "Login fails",
  customer: "Globex",
  priority: "HIGH" as const,
  status: "NEW" as const,
  assignee: null,
  version: 1,
  ...over,
});

const detail = (over: object = {}) => ({
  ...summary(),
  description: "",
  createdAt: "2026-01-01T00:00:00+00:00",
  updatedAt: "2026-01-01T00:00:00+00:00",
  history: [],
  ...over,
});

const boardRequest = { query: BoardDocument, variables: { search: null, assignee: null } };

/** A client whose subscription events the test pushes by hand. */
function liveClient(mocks: NonNullable<MockedProviderProps["mocks"]>) {
  const events = new MockSubscriptionLink();
  const client = new ApolloClient({
    cache: new InMemoryCache(),
    queryDeduplication: false,
    link: ApolloLink.split(
      ({ operationType }) => operationType === OperationTypeNode.SUBSCRIPTION,
      events,
      new MockLink(mocks),
    ),
  });
  const push = (kind: string, item: object | null) =>
    act(async () => events.simulateResult({ result: { data: { caseEvents: { __typename: "CaseEvent", kind, case: item } } } }));
  return { client, push };
}

test("the board puts each case in the column for its status", async () => {
  const cases = [summary(), summary({ id: "2", title: "Refund", status: "PENDING" })];
  render(
    <MockedProvider mocks={[{ request: boardRequest, result: { data: { cases } } }]}>
      <Board actor="t" />
    </MockedProvider>,
  );
  const pending = await screen.findByRole("region", { name: "Pending" });
  expect(within(pending).getByText("Refund")).toBeTruthy();
  expect(within(screen.getByRole("region", { name: "New" })).getByText("Login fails")).toBeTruthy();
});

test("a live change moves the card without refetching", async () => {
  const { client, push } = liveClient([{ request: boardRequest, result: { data: { cases: [summary()] } } }]);
  render(
    <ApolloProvider client={client}>
      <Board actor="t" />
    </ApolloProvider>,
  );
  await screen.findByText("Login fails");
  await push("CHANGED", summary({ status: "OPEN", version: 2 }));
  const open = screen.getByRole("region", { name: "Open" });
  expect(await within(open).findByText("Login fails")).toBeTruthy();
});

test("SYNC refetches, so changes missed while disconnected appear", async () => {
  const { client, push } = liveClient([
    { request: boardRequest, result: { data: { cases: [summary()] } } },
    { request: boardRequest, result: { data: { cases: [summary({ title: "Created while offline" }) ] } } },
  ]);
  render(
    <ApolloProvider client={client}>
      <Board actor="t" />
    </ApolloProvider>,
  );
  await screen.findByText("Login fails");
  await push("SYNC", null);
  expect(await screen.findByText("Created while offline")).toBeTruthy();
});

test("a stale save shows the conflict message and the latest values", async () => {
  const request = { query: CasePageDocument, variables: { id: "1" } };
  const message = "Someone else changed this case after you loaded it.";
  const { client } = liveClient([
    { request, result: { data: { case: detail() } } },
    {
      request: {
        query: ChangeStatusDocument,
        variables: { id: "1", status: "RESOLVED", expectedVersion: 1, actor: "t" },
      },
      result: { errors: [new GraphQLError(message, { extensions: { code: "CONFLICT" } })] },
    },
    { request, result: { data: { case: detail({ status: "PENDING", version: 2 }) } } },
  ]);
  render(
    <ApolloProvider client={client}>
      <CasePage id="1" actor="t" />
    </ApolloProvider>,
  );
  const select = (await screen.findByLabelText("Status")) as HTMLSelectElement;
  fireEvent.change(select, { target: { value: "RESOLVED" } });
  fireEvent.click(screen.getByText("Save status"));

  expect((await screen.findByRole("alert")).textContent).toContain(message);
  await vi.waitFor(() => expect(select.value).toBe("PENDING"));
});

test("a live change during an edit warns before saving", async () => {
  const { client, push } = liveClient([
    { request: { query: CasePageDocument, variables: { id: "1" } }, result: { data: { case: detail() } } },
  ]);
  render(
    <ApolloProvider client={client}>
      <CasePage id="1" actor="t" />
    </ApolloProvider>,
  );
  fireEvent.change(await screen.findByLabelText("Status"), { target: { value: "RESOLVED" } });
  await push("CHANGED", detail({ status: "OPEN", version: 2 }));
  expect(await screen.findByText(/changed while you were editing/)).toBeTruthy();
});

test("the connection badge follows the connection state", () => {
  let state: ConnectionState = "live";
  let notify = () => {};
  const connection = {
    getState: () => state,
    subscribe: (listener: () => void) => ((notify = listener), () => {}),
    setPaused: vi.fn(),
  };
  render(<ConnectionBadge connection={connection as never} />);
  expect(screen.getByRole("status").textContent).toBe("Live");
  act(() => {
    state = "reconnecting";
    notify();
  });
  expect(screen.getByRole("status").textContent).toContain("Reconnecting");
  fireEvent.click(screen.getByRole("button"));
  expect(connection.setPaused).toHaveBeenCalledWith(true);
});
