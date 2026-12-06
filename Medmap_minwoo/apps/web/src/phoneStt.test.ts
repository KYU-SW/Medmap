import { expect, test } from "vitest";
import { within } from "./phoneStt";

test("within gives up on a recognizer call that never answers, and passes an answer through", async () => {
  await expect(within(new Promise(() => undefined), 10)).rejects.toThrow("no answer");
  await expect(within(Promise.resolve(1), 10)).resolves.toBe(1);
});
