import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { run } from "./workflow.js";

export const server = new Server(
  { name: "multilingual-content-pipeline", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler("list_tools", async () => ({
  tools: [
    {
      name: "localize_content",
      description: "Translate and localize content into multiple languages",
      inputSchema: { type: "object", properties: {          content: { type: "string", description: "Source content" },
          languages: { type: "string", description: "Comma-separated language codes (e.g. es,fr,de)" },
      }, required: ["content", "languages"] },
    },
  ],
}));

server.setRequestHandler("call_tool", async (request) => {
  const { name, arguments: args } = request.params;
  if (name === "localize_content") {
    const result = await run(args);
    return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
  }
  throw new Error("Unknown tool");
});
