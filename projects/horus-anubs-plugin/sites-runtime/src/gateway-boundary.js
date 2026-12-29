// Pure /mcp gateway identity boundary + shared response helpers.
// No HTML/raw imports, so it loads in plain Node offline tests.
export const RUNTIME_VERSION = "0.2.0-lab.1";
export const BASE_HEADERS = Object.freeze({
  "cache-control": "no-store",
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer"
});
export const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status,
  headers: { "content-type": "application/json", ...BASE_HEADERS }
});
export const hasGatewayIdentity = request => Boolean(
  request.headers.get("oai-authenticated-user-id") &&
  request.headers.get("oai-authenticated-user-email")
);
export const boundaryEnforced = env => env?.HORUS_REQUIRE_GATEWAY_IDENTITY === "true";
// Returns a 401 Response when the boundary is enforced and identity is missing; otherwise null.
export function mcpBoundaryResponse(request, env) {
  if (boundaryEnforced(env) && !hasGatewayIdentity(request)) {
    return json({ error: "authenticated_gateway_identity_required" }, 401);
  }
  return null;
}
export function healthPayload(env) {
  return {
    status: "ok",
    version: RUNTIME_VERSION,
    vault_version: "0.2.0-alpha.1",
    mode: "SANDBOX_ONLY",
    stored: false,
    mcp_gateway_boundary_enforced: boundaryEnforced(env)
  };
}
