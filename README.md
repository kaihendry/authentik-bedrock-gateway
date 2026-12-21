# Authentik + AgentCore MCP echo

The `authentik-echo` CloudFormation stack in AWS account `806486808434` exposes
one tool, `test___echo`. It returns `{"echo": "<message>"}` for strings up to
1024 characters. No model, database or external service is called by the Lambda.
The Lambda execution role has no permissions. The Gateway role can invoke only
that function and trusts AgentCore for this account, region and gateway name
prefix. See [AWS Gateway role permissions](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-prerequisites-permissions.html).

The initial deployment in `eu-west-1` is at
<https://authentik-echo-exg89qfufc.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/mcp>.
Run `./stack url` after deploying to get the current URL. A replacement gateway
gets a new suffix.

Planning an Okta deployment? See [Moving browser login to Okta](#moving-browser-login-to-okta).
The running demo and deployment scripts still use Authentik.

## Add to Claude Code

Run once, from any directory. This makes the server available in all your projects.

```sh
claude mcp add -s user --transport http my-mcp https://authentik-echo-exg89qfufc.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/mcp
```

In Claude Code, open `/mcp`, choose `my-mcp` and select **Authenticate**.
You can also run `claude mcp login my-mcp` directly. The add command registers
the server. Sign-in opens the browser at `id.dabase.com`. Sign in as `ohendry`
and approve **AgentCore Echo Claude**. An existing session may skip the password
screen.

## Test my-mcp after signing in

Run `claude mcp get my-mcp` in a terminal. Look for **Connected**. In Claude
Code, open `/mcp` and select `my-mcp` to check that it offers `test___echo`.
The name combines the AgentCore target `test`, three underscores and the
tool name `echo`.

Paste this into Claude Code, changing the message if you like.

> Use the my-mcp server to call test___echo with message "Kai-7319".
> Show the tool result. If you cannot call it, report the error.

Approve the call if prompted. Look for the **tool call** in the conversation
and expand its result. The Lambda should return

```json
{"echo":"Kai-7319"}
```

The tool call confirms that Claude reached the Lambda through the gateway.
A plain text reply alone could just be Claude repeating the prompt.
Use a non-sensitive string of at most 1024 characters.

If Claude shows **Needs authentication**, run `claude mcp login my-mcp`.
If switching accounts lands you on an “internal users” error, leave
`ohendry` signed in and run that command again. The error comes from the
Authentik dashboard. Restarting login from Claude returns you to the
application consent flow. No account type change is needed.

### Disconnect

To disconnect, run `claude mcp logout my-mcp` then
`claude mcp remove -s user my-mcp`. If you previously used a project-local
entry named `authentik-echo`, remove that old entry in its project with
`claude mcp remove -s local authentik-echo`.

## Why adding just the URL works

**The breakthrough was letting Claude identify itself with its own public
URL.** [Claude Code](https://code.claude.com/docs/en/mcp) supports a Client ID
Metadata Document (CIMD). Its URL doubles as the OAuth client ID.
We registered [Claude's published URL](https://claude.ai/oauth/claude-code-client-metadata)
once in Authentik and used the same string as the JWT audience in AgentCore.

The first URL-only attempt failed before browser login. Claude tried Dynamic
Client Registration, but [Authentik's registration endpoint](https://docs.goauthentik.io/add-secure-apps/providers/oauth2/dynamic-client-registration/)
requires a bearer token with registration privileges. A new Claude install
doesn't have one. Supplying a client ID and callback port manually worked,
but every user would have needed those details.

The missing piece was **advertising the metadata option**. These are the
steps in the setup tested with Claude Code 2.1.353 and Authentik 2026.11.1.

1. AgentCore rejects an anonymous request with HTTP 401. Its
   [protected resource metadata](https://authentik-echo-exg89qfufc.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/.well-known/oauth-protected-resource)
   tells Claude which Authentik provider to use and advertises `openid` and
   `offline_access`.
2. Claude reads the provider's [OAuth discovery document](https://id.dabase.com/.well-known/oauth-authorization-server/application/o/agentcore-echo-claude).
   [One Caddy route](id.dabase.com.conf) serves that exact path with
   `"client_id_metadata_document_supported": true`. Claude now sends
   `https://claude.ai/oauth/claude-code-client-metadata` as its client ID.
3. [The Authentik Blueprint](authentik.yaml) registers that public client
   in advance. It accepts Claude's randomly chosen port only on
   `localhost` or `127.0.0.1` at `/callback`. The policy requires `ohendry`
   and S256 PKCE. After consent, Claude exchanges the code and manages refresh.
4. [AgentCore](template.yaml) uses Authentik's separate
   [OIDC discovery document](https://id.dabase.com/application/o/agentcore-echo-claude/.well-known/openid-configuration)
   to find the issuer and signing keys. It checks the JWT against the
   Claude audience before invoking the tool.

This setup supports the specific Claude Code client registered here. The new
Caddy route serves only static public metadata. Authentik still handles login
and issues tokens. If the provider slug or endpoints change, update the Caddy
document alongside the Blueprint and gateway. Keep credentials, tokens and
`.envrc` out of Git and logs.

## Moving browser login to Okta

**Okta publishes both discovery paths. The part to test is whether Claude
can identify itself using only the gateway URL.** Start with a native app
and a fixed callback port to verify browser login. Then try CIMD if you
need URL-only registration. This plan has not been tested against an Okta
tenant. It uses Okta directly, with no Authentik or Caddy in the login path.

### How Okta login reaches the echo tool

Okta signs the access token. Bedrock AgentCore Gateway checks it before
invoking Lambda. The user's password stays between the browser and Okta.

```mermaid
sequenceDiagram
    actor User as User in browser
    participant Claude as Claude Code
    participant Okta as Okta
    participant GW as AgentCore Gateway
    participant Echo as Echo Lambda

    Note over Claude,GW: Discover where to sign in
    Claude->>GW: MCP request without a token
    GW-->>Claude: 401 with resource metadata URL
    Claude->>GW: Get protected resource metadata
    GW-->>Claude: Okta issuer and required scope
    Claude->>Okta: Get OAuth metadata
    Okta-->>Claude: Authorization and token endpoints

    Note over User,Okta: Sign in with authorization code and PKCE
    Claude->>User: Open sign-in URL with PKCE challenge
    User->>Okta: Sign in and complete MFA if required
    Okta->>Okta: Check app assignment and access policy
    Okta-->>User: Redirect to localhost with a code
    User->>Claude: Deliver code to callback
    Claude->>Okta: Exchange code and PKCE verifier
    Okta-->>Claude: Signed access token

    Note over Claude,Echo: Invoke the tool
    Claude->>GW: tools/call test___echo with bearer token
    opt Signing keys needed
        GW->>Okta: Fetch OIDC metadata and public keys
        Okta-->>GW: Issuer and signing keys
    end
    GW->>GW: Verify signature, issuer and expiry
    GW->>GW: Check audience, client ID and mcp.echo scope
    alt Token valid and access allowed
        GW->>Echo: Invoke with gateway IAM role
        Echo-->>GW: Echoed message
        GW-->>Claude: MCP tool result
    else Invalid token or insufficient access
        GW-->>Claude: Reject request without invoking Lambda
    end
```

The fixed-port and URL-only options below use the same flow. They differ
in how Claude identifies itself to Okta and which callback port it uses.

### 1. Configure the API and check discovery

In **Security → API → Authorization Servers**, use an Okta
[custom authorization server](https://developer.okta.com/docs/concepts/auth-servers/).
The org server issues access tokens for Okta's own APIs. Production use of a
custom server requires API Access Management. The `default` server, if
available, is a custom server. Check that it has an applicable access policy.

Set the API audience to the exact deployed gateway URL including `/mcp`.
This aligns the [MCP resource parameter](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization#resource-parameter-implementation)
with the intended recipient of the access token. Define a custom scope
`mcp.echo`. Use the same Okta domain throughout, including any custom domain.
Replace the example domain and server ID below.

```sh
okta=https://example.okta.com
as_id=default
issuer="$okta/oauth2/$as_id"
curl -fsS "$okta/.well-known/oauth-authorization-server/oauth2/$as_id" |
  jq '{issuer, authorization_endpoint, token_endpoint, code_challenge_methods_supported,
       client_id_metadata_document_supported, registration_endpoint}'
curl -fsS "$issuer/.well-known/openid-configuration" | jq '{issuer, jwks_uri}'
```

The first document is for Claude. The second is for AgentCore. Both should
report exactly `$issuer`. Check for S256 and a reachable signing key set.
Okta can omit custom scopes from discovery, so verify `mcp.echo` in the
authorization server configuration.

### 2. Choose how Claude identifies itself

**For URL-only setup**, check that the org has
[Okta CIMD registration](https://developer.okta.com/docs/guides/app-cimd-registration/main/)
enabled and that Claude sees `client_id_metadata_document_supported: true`.
Register a new custom OIDC native app through the Okta Apps API with
`settings.oauthClient.cimdClient` set to `true` and `cimdUrl` set to
`https://claude.ai/oauth/claude-code-client-metadata`. Use the exact URL.
Okta reads the client settings from that document. Conversion of an existing
app is permanent, so use a new integration for the pilot.

**Verify compatibility before rollout.** [Claude's document](https://claude.ai/oauth/claude-code-client-metadata)
declares a public client with `token_endpoint_auth_method: none`, loopback
callbacks without ports, and no signing keys. Okta documents PKCE for public
clients but also lists a key requirement for CIMD. Test the actual code
exchange and Claude's random loopback port. Accepting the registration URL
alone proves neither. A `registration_endpoint` alone also doesn't guarantee
anonymous registration. Okta has a separate
[`okta.clients.register` permission](https://developer.okta.com/docs/api/oauth2/).
Do not give that privilege to Claude or advertise unsupported capabilities
with a copy of the Caddy route.

**For the fixed-port setup**, create an [OIDC Native Application](https://developer.okta.com/docs/guides/implement-grant-type/authcodepkce/main/)
with client authentication **None**, Authorization Code with S256 PKCE,
Refresh Token and the exact sign-in redirect URI `http://localhost:8765/callback`.
Keep the Okta-generated public client ID. This still gives users browser
login without distributing a secret.

For either path, assign only the intended test group to the app. Create an
[access policy and rule](https://developer.okta.com/docs/guides/customize-authz-server/main/)
for that app and group covering the grants above and the scopes
`mcp.echo`, `openid` and `offline_access`. Check rule priority. For CIMD,
use the app instance ID in the policy's `clients.cimd` condition as Okta
documents. Group assignment replaces the Authentik `ohendry` policy.

### 3. Configure the gateway's JWT authorizer

For an Okta pilot, adapt `Gateway.Properties.AuthorizerConfiguration` in
[template.yaml](template.yaml). Keep `AuthorizerType: CUSTOM_JWT`. This
example assumes the native app. Substitute your issuer, actual MCP URL and
public client ID. For CIMD, change `MatchValueString` to Claude's metadata URL.

```yaml
AuthorizerConfiguration:
  CustomJWTAuthorizer:
    DiscoveryUrl: https://example.okta.com/oauth2/default/.well-known/openid-configuration
    AllowedAudience: ['https://example-gateway.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/mcp']
    AllowedScopes: [mcp.echo]
    CustomClaims:
      - InboundTokenClaimName: cid
        InboundTokenClaimValueType: STRING
        AuthorizingClaimMatchValue:
          ClaimMatchOperator: EQUALS
          ClaimMatchValue:
            MatchValueString: 'REPLACE_WITH_OKTA_CLIENT_ID'
```

Check the [Okta access token claims](https://developer.okta.com/docs/concepts/oauth-claims/)
locally without printing tokens. Expect `iss` to match the custom server,
`aud` to identify the gateway, `cid` to identify Claude and `scp` to
include `mcp.echo`. [AgentCore's JWT authorizer](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/inbound-jwt-authorizer.html)
checks `AllowedClients` against `client_id`, hence the explicit `cid` rule.
Any one allowed scope suffices, so keep only `mcp.echo` in `AllowedScopes`.
Test that a token without it fails, even if it has `openid` or `offline_access`.

### 4. Pilot and cut over

Use a separate test gateway and Claude name. The current `./stack deploy`
selects Authentik and `./smoke` expects Authentik discovery. Neither installs
or validates Okta. Parameterize those choices before automating a cutover.
Check the pilot's HTTP 401 challenge and protected resource metadata first.
`authorization_servers` should identify the Okta issuer.

```sh
gateway='https://example-gateway.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/mcp'
curl -sS -D - -o /dev/null -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' "$gateway" |
  grep -Ei '^HTTP/|^www-authenticate:'
curl -fsS "${gateway%/mcp}/.well-known/oauth-protected-resource" |
  jq '{resource, authorization_servers, scopes_supported}'
```

For the native app, substitute the generated public ID and run

```sh
client_id='REPLACE_WITH_OKTA_CLIENT_ID'
claude mcp add -s user --transport http --client-id "$client_id" \
  --callback-port 8765 okta-echo "$gateway"
```

For CIMD, run `claude mcp add -s user --transport http okta-echo "$gateway"`
instead. If switching paths, update the gateway's `cid` rule and remove
the previous pilot entry with `claude mcp remove -s user okta-echo` first.
Then sign in and check the connection.

```sh
claude mcp login okta-echo
claude mcp get okta-echo
```

If automatic discovery or scope selection fails, use
[Claude Code's OAuth settings](https://code.claude.com/docs/en/mcp)
to set `oauth.authServerMetadataUrl` to the first discovery URL and
`oauth.scopes` to `openid offline_access mcp.echo`.
Confirm an assigned user can list and invoke `test___echo` and refresh
the session. Verify rejection for an unassigned user, a wrong audience
and a missing API scope. Keep the shared Authentik setup for `my-skills`
until that separate Runtime has migrated too.

## Deploy the infrastructure

Use AWS CLI v2 with a signed-in `agentcore` profile configured for `eu-west-1`,
and SSH access to `five` with Docker Compose access in `~/authentik`. The stack
helper explicitly selects the profile and configured region and checks STS
before each operation. Use the helper for deployment and deletion. The deploying
principal needs CloudFormation, IAM role creation and passing, Lambda and
AgentCore provisioning permissions. No AWS credentials go into the template.

1. On a fresh install, check that the names in `authentik.yaml`, the client IDs
   and the generated service account username below are unused. For a repeat install, verify
   they belong to this test. The Blueprint references Authentik's default flows,
   OpenID and offline access scope mappings and RSA signing certificate. It was tested on 2026.11.1.
2. From this directory, validate and import the native Blueprint. The helper
   streams it into a temporary directory in the server container, outside
   automatic discovery. It defaults to dry run. It does not supply a secret
   or change any existing user.
3. On five, compare `id.dabase.com.conf` in this repo with
   `~/authentik/id.dabase.com.conf` and the active copy at
   `/etc/caddy/caddy.conf.d/id.dabase.com.conf`. Back up the originals.
   Merge the single OAuth metadata route into both copies, keeping other
   paths proxied to Authentik. Preserve unrelated site settings. Run
   `sudo caddy validate --config /etc/caddy/Caddyfile` and, on success,
   `sudo caddy reload --config /etc/caddy/Caddyfile`. The deployed host
   has a backup at `~/authentik/id.dabase.com.conf.pre-agentcore`.
4. Check both discovery endpoints, then validate and deploy the stack.

```sh
./blueprint --dry-run
./blueprint --apply
curl -fsS https://id.dabase.com/.well-known/oauth-authorization-server/application/o/agentcore-echo-claude
curl -fsS https://id.dabase.com/application/o/agentcore-echo-claude/.well-known/openid-configuration
./stack validate
./stack deploy
./stack url
```

## Test the deployed login

Run `./smoke` to check anonymous rejection, protected resource metadata,
discovery and the redirect to Authentik without entering any credentials.
Complete the user sign-in and tool test in Claude as described above.

The [CUSTOM_JWT authorizer](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-create-api.html)
uses a single provider-specific issuer and audience. The default deployment
trusts `https://id.dabase.com/application/o/agentcore-echo-claude/` and
`https://claude.ai/oauth/claude-code-client-metadata`. The earlier confidential service client
remains separate. Its tokens are rejected in browser mode.

### Optional service test for operators

Switching the stack to the service client **interrupts browser access**.
Only use this for a dedicated machine-to-machine test window. Restore browser
login with `./stack deploy` afterwards, even if the service test fails.

```sh
./stack deploy-service
./smoke --service
./stack deploy
./smoke
```

Service mode trusts the `agentcore-echo` issuer and audience
`agentcore-echo-806486808434`. The service test runs in the Authentik server
container on five, leaving its secret there. It checks anonymous rejection,
authenticated `tools/list` and the exact `tools/call` echo response. Authentik
generates the service account `ak-AgentCore Echo Test-client_credentials`
under `goauthentik.io/apps/agentcore-echo` on first use.

## Tear down

1. Run `./stack delete` in the deployment region. It checks STS, deletes
   `authentik-echo` and waits for removal of the target, gateway, function and
   both roles. AWS usage charges can apply while using the gateway and Lambda.
2. In Authentik Admin, verify the application slugs `agentcore-echo-claude`
   and `agentcore-echo`. Remove their policy bindings, these two applications
   and the associated **AgentCore Echo Claude** and **AgentCore Echo Test**
   providers. Check each deletion preview before confirming.
3. Remove the unused **AgentCore Echo Claude login** and **AgentCore Echo Test
   service only** expression policies. Delete only the generated service account
   above after verifying its path and type. Keep `ohendry`, the shared signing
   key, mappings, flows and all other users and clients intact.
4. Remove the gateway-specific metadata route from both copies of the
   Authentik Caddy site. Preserve the Authentik reverse proxy and any later
   changes. Validate and reload Caddy as above.
