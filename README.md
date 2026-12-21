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

## Sign in from a Claude Code project

Run the helper from the project where you want to use the gateway. It uses
`jq` and `./stack url` (AWS profile `agentcore`) to add the server at local
scope, then launches Claude Code's browser sign-in. Tested with Claude Code
2.1.353. If you already registered the old header-based entry in this project,
remove it first with `claude mcp remove --scope local authentik-echo`.

```sh
/Users/hendry/tmp/806486808434-gateway/claude-add
claude
```

Sign in as `ohendry` on `id.dabase.com` and approve **AgentCore Echo Claude**.
An existing Authentik session can skip the password screen. Keep port 8765
free on the machine running Claude. In Claude, check `/mcp`, then ask
“Call test___echo with the message Hello Kai and show the returned value.”
Expect `{"echo":"Hello Kai"}`. To repeat login for the registered server run
`claude mcp login authentik-echo`. To disconnect, run `claude mcp logout authentik-echo`
and remove the local entry as above.

For a workstation without AWS access, the equivalent commands for the initial
deployment are

```sh
claude mcp add-json --scope local authentik-echo '{
  "type": "http",
  "url": "https://authentik-echo-exg89qfufc.gateway.bedrock-agentcore.eu-west-1.amazonaws.com/mcp",
  "oauth": {
    "clientId": "agentcore-echo-claude-806486808434",
    "callbackPort": 8765,
    "authServerMetadataUrl": "https://id.dabase.com/application/o/agentcore-echo-claude/.well-known/openid-configuration",
    "scopes": "openid offline_access"
  }
}'
claude mcp login authentik-echo
```

The [Claude Code OAuth configuration](https://code.claude.com/docs/en/mcp)
uses a public client with an exact `http://localhost:8765/callback` redirect,
authorization code with S256 PKCE and explicit consent. An Authentik policy
checks the username and PKCE method. Claude manages the five-minute access
token and can request a refresh token through `offline_access`. Keep tokens,
secrets and `.envrc` out of Git, shell arguments and logs.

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
3. Check discovery, then validate and deploy the stack with its two IAM roles.

```sh
./blueprint --dry-run
./blueprint --apply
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
`agentcore-echo-claude-806486808434`. The earlier confidential service client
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
