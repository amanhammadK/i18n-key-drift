import { describe, it, expect } from "vitest";
import { run } from "../src/workflow.js";

describe("Multilingual Content Pipeline", () => {
  it("should execute workflow", async () => {
    const r = await run({test: true});
    expect(r).toBeDefined();
    expect(r).toHaveProperty("configured");
    expect(r).toHaveProperty("segmentCount");
    expect(r).toHaveProperty("languages");
    expect(r).toHaveProperty("localized");
  });
});
