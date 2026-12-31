import { ApolloClient, ApolloLink, HttpLink, InMemoryCache } from "@apollo/client";
import { GraphQLWsLink } from "@apollo/client/link/subscriptions";
import { OperationTypeNode } from "graphql";
import { createLiveConnection } from "./connection";

const scheme = location.protocol === "https:" ? "wss" : "ws";
export const connection = createLiveConnection(`${scheme}://${location.host}/graphql`);

export const apollo = new ApolloClient({
  // Subscriptions go over the WebSocket; queries and mutations over HTTP.
  link: ApolloLink.split(
    ({ operationType }) => operationType === OperationTypeNode.SUBSCRIPTION,
    new GraphQLWsLink(connection.client),
    new HttpLink({ uri: "/graphql" }),
  ),
  // Cases are cached by id, so one update reaches every place that shows it.
  cache: new InMemoryCache({ typePolicies: { Case: { fields: { history: { merge: false } } } } }),
  // A refetch after reconnecting must not reuse a request sent before the drop.
  queryDeduplication: false,
});
