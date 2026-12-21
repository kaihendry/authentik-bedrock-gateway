"""Run in the Authentik server's ak shell, or locally with a hidden prompt."""
import getpass
import json
import os
import re
import secrets
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin
from urllib.request import HTTPRedirectHandler, Request, build_opener

CLIENT = "agentcore-echo-806486808434"
TOKEN_URL = "https://id.dabase.com/application/o/token/"
URL = os.environ["GATEWAY_URL"]
if not re.fullmatch(
    r"https://authentik-echo-[a-z0-9]{10}\.gateway\.bedrock-agentcore\."
    r"[a-z0-9-]+\.amazonaws\.com/mcp", URL
):
    raise SystemExit("Unexpected gateway URL")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


http = build_opener(NoRedirect)


def browser_check():
    issuer = "https://id.dabase.com/application/o/agentcore-echo-claude/"
    metadata_url = urljoin(URL, "/.well-known/oauth-protected-resource")
    with http.open(metadata_url, timeout=15) as response:
        resource = json.load(response)
    if (resource["resource"] != URL or
            issuer.rstrip("/") not in [s.rstrip("/") for s in resource["authorization_servers"]]):
        raise SystemExit("Gateway is not configured for Claude login")
    if not {"openid", "offline_access"}.issubset(resource["scopes_supported"]):
        raise SystemExit("Missing gateway login scopes")
    oauth_metadata = "https://id.dabase.com/.well-known/oauth-authorization-server/application/o/agentcore-echo-claude"
    with http.open(oauth_metadata, timeout=15) as response:
        metadata = json.load(response)
    endpoint = "https://id.dabase.com/application/o/authorize/"
    if (metadata["issuer"] != issuer or metadata["authorization_endpoint"] != endpoint
            or metadata.get("client_id_metadata_document_supported") is not True
            or metadata.get("token_endpoint") != TOKEN_URL
            or "S256" not in metadata["code_challenge_methods_supported"]):
        raise SystemExit("Unexpected Authentik discovery document")
    # Exercise only the first redirect. No browser session or callback is needed.
    port = 49152 + secrets.randbelow(16384)
    query = urlencode(dict(client_id="https://claude.ai/oauth/claude-code-client-metadata",
                           redirect_uri=f"http://localhost:{port}/callback", resource=URL,
                           response_type="code", scope="openid offline_access",
                           state=secrets.token_urlsafe(), code_challenge_method="S256",
                           code_challenge=secrets.token_urlsafe(32)))
    try:
        http.open(endpoint + "?" + query, timeout=15)
    except HTTPError as error:
        location = urljoin(endpoint, error.headers.get("Location", ""))
        if error.code == 302 and location.startswith("https://id.dabase.com/if/flow/"):
            print("PKCE authorization redirects to Authentik. Sign in with Claude to test echo.")
            return
    raise SystemExit("Expected a redirect to Authentik sign-in")


def token():
    if os.environ.get("IN_AUTHENTIK") == "1":
        from authentik.providers.oauth2.models import OAuth2Provider

        secret = OAuth2Provider.objects.get(client_id=CLIENT).client_secret
    else:
        if not sys.stdin.isatty():
            raise SystemExit("A terminal is required for the secret prompt")
        secret = getpass.getpass("AgentCore Echo Test client secret: ")
    body = urlencode(dict(client_id=CLIENT, client_secret=secret,
                          grant_type="client_credentials", scope="openid"))
    with http.open(TOKEN_URL, body.encode(), timeout=20) as response:
        return json.load(response)["access_token"]


def rpc(method, params, bearer=None, number=1):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    request = {"jsonrpc": "2.0", "id": number, "method": method, "params": params}
    req = Request(URL, json.dumps(request).encode(), headers)
    with http.open(req, timeout=30) as response:
        if not bearer:
            raise SystemExit("Anonymous request unexpectedly accepted")
        reply = json.load(response)
        if reply.get("id") != number or "result" not in reply:
            raise SystemExit(method + " failed (JSON-RPC error)")
        return reply["result"]


def test():
    try:
        rpc("tools/list", {})
    except HTTPError as error:
        if error.code not in (401, 403):
            raise
        print("Anonymous tools/list rejected, HTTP", error.code)
    if os.environ.get("ANONYMOUS_ONLY") == "1":
        return
    if os.environ.get("BROWSER_CHECK") == "1":
        return browser_check()

    bearer = token()
    tools = rpc("tools/list", {}, bearer)["tools"]
    if [tool["name"] for tool in tools] != ["test___echo"]:
        raise SystemExit("Expected only test___echo")
    print("Authorized tools/list returned test___echo")
    message = "Hello from Authentik"
    result = rpc("tools/call", {"name": "test___echo", "arguments": {"message": message}},
                 bearer, 2)
    content = result["content"]
    if (result.get("isError") or len(content) != 1
            or content[0]["type"] != "text"
            or json.loads(content[0]["text"]) != {"echo": message}):
        raise SystemExit("Echo response did not match")
    print("Authorized tools/call echoed", message)


try:
    test()
except HTTPError as error:
    raise SystemExit(f"HTTP {error.code} from {error.url.split('?')[0]}") from None
except Exception as error:
    # Never dump authentication responses or request headers.
    raise SystemExit(f"Test failed ({type(error).__name__})") from None
