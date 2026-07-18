import { describe, it, expect } from "vitest";
import { execute, getStatus } from "../src/workflow.js";
describe("multilingual-content-pipeline", () => {
  it("should execute workflow", async () => {
    const r = await execute({ test: true });
    expect(r).toHaveProperty("executionId");
    expect(r).toHaveProperty("status", "completed");
  });
});
