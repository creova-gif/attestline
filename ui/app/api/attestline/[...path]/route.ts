import { NextRequest, NextResponse } from "next/server";

const API_BASE = (process.env.ATTESTLINE_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);
const API_TOKEN = process.env.ATTESTLINE_API_TOKEN ?? "";
// When set, the deployment token is never attached: every caller must supply
// its own Authorization header. Use this when the UI is reachable beyond
// localhost — otherwise any visitor would inherit the deployment credential.
const UI_PUBLIC = process.env.ATTESTLINE_UI_PUBLIC === "1";

async function proxy(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  const target = `${API_BASE}/v1/${path.join("/")}${req.nextUrl.search}`;
  const headers: Record<string, string> = { Accept: "application/json" };
  // Caller-supplied credential wins (per-user org key); the deployment token
  // is the fallback and is skipped entirely in public mode.
  const callerAuth = req.headers.get("authorization")?.trim() ?? "";
  if (callerAuth) {
    headers.Authorization = callerAuth;
  } else if (API_TOKEN && !UI_PUBLIC) {
    headers.Authorization = `Bearer ${API_TOKEN}`;
  }
  const init: RequestInit = {
    method: req.method,
    headers,
    cache: "no-store",
  };
  if (req.method !== "GET" && req.method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    init.body = await req.text();
  }
  try {
    const upstream = await fetch(target, init);
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        "Content-Type":
          upstream.headers.get("content-type") ?? "application/json",
      },
    });
  } catch {
    return NextResponse.json(
      { error: `Attestline API unreachable at ${API_BASE}` },
      { status: 502 },
    );
  }
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as DELETE };
