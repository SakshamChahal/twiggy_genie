/**
 * Lightweight MCP Streamable HTTP (JSON-RPC 2.0) client for Next.js server routes.
 * Calls the exact same Twiggy MCP Server (/mcp) exposed to MCP Inspector, Claude Desktop, and Cursor.
 */

const MCP_URL = process.env.MCP_SERVER_URL || "http://127.0.0.1:8001/mcp";

interface JsonRpcResponse {
  jsonrpc?: string;
  id?: number | string | null;
  result?: {
    structuredContent?: Record<string, unknown>;
    content?: Array<{ type: string; text?: string }>;
    isError?: boolean;
  };
  error?: { code: number; message: string };
}

function parseMcpBody(text: string, contentType: string): JsonRpcResponse {
  if (contentType.includes("text/event-stream")) {
    const lines = text.split(/\r?\n/);
    let lastData = "";
    for (const line of lines) {
      if (line.startsWith("data:")) {
        const chunk = line.slice(5).trim();
        if (chunk && chunk !== "[DONE]") lastData = chunk;
      }
    }
    if (lastData) return JSON.parse(lastData) as JsonRpcResponse;
  }
  return JSON.parse(text) as JsonRpcResponse;
}

export async function callTwiggyMcpTool(
  bearerToken: string,
  toolName: string,
  args: Record<string, unknown>
): Promise<Record<string, unknown>> {
  const res = await fetch(MCP_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
      Authorization: `Bearer ${bearerToken}`,
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: Date.now(),
      method: "tools/call",
      params: {
        name: toolName,
        arguments: args,
      },
    }),
    cache: "no-store",
  });

  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    return {
      ok: false,
      error_code: `MCP_HTTP_${res.status}`,
      error_message: errText || `MCP server returned HTTP ${res.status}`,
    };
  }

  const contentType = res.headers.get("content-type") || "";
  const rawText = await res.text();
  const payload = parseMcpBody(rawText, contentType);

  if (payload.error) {
    return {
      ok: false,
      error_code: `MCP_RPC_${payload.error.code}`,
      error_message: payload.error.message,
    };
  }

  if (payload.result?.structuredContent) {
    return payload.result.structuredContent;
  }

  const firstText = payload.result?.content?.find((c) => c.type === "text")?.text;
  if (firstText) {
    try {
      return JSON.parse(firstText) as Record<string, unknown>;
    } catch {
      return { ok: !payload.result?.isError, text: firstText };
    }
  }

  return { ok: !payload.result?.isError };
}
