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
