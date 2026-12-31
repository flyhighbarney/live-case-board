import type { Status } from "./gql";

export const STATUSES: Status[] = ["NEW", "OPEN", "PENDING", "RESOLVED"];

export const label = (value: string) => value[0] + value.slice(1).toLowerCase();
