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
screen. Ask Claude to “Call test___echo with the message Hello Kai and show
the result.” Expect `{"echo":"Hello Kai"}`.

To disconnect, run `claude mcp logout my-mcp` then
`claude mcp remove -s user my-mcp`. If you previously used a project-local
entry named `authentik-echo`, remove that old entry in its project with
`claude mcp remove -s local authentik-echo`.

## How Claude discovers sign-in

The gateway advertises the dedicated Authentik provider. A single RFC 8414
route on the Authentik Caddy host tells [Claude Code](https://code.claude.com/docs/en/mcp)
to use its [public client metadata URL](https://claude.ai/oauth/claude-code-client-metadata)
as the client ID. This exact URL is registered in Authentik and allowed by
the gateway. This is a pinned registration for Claude Code. It creates no
dynamic clients and needs no client secret. The original Authentik OIDC
discovery document still supplies AWS with its issuer and signing keys.

The browser flow requires S256 PKCE and a loopback callback at `/callback`
on Claude's chosen port. The login policy allows only `ohendry`. Claude handles
token exchange and refresh. Keep credentials, tokens and `.envrc` out of Git
and logs.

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
