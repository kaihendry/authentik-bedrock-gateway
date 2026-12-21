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

## Set up

Use AWS CLI v2 with a signed-in `agentcore` profile configured for `eu-west-1`,
and SSH access to `five` with Docker Compose access in `~/authentik`. The stack
helper explicitly selects the profile and configured region and checks STS
before each operation. Use the helper for deployment and deletion. The deploying
principal needs CloudFormation, IAM role creation and passing, Lambda and
AgentCore provisioning permissions. No AWS credentials go into the template.

1. On a fresh install, check that the names in `authentik.yaml`, the client ID
   and the generated username below are unused. For a repeat install, verify
   they belong to this test. The Blueprint references Authentik's default flows,
   OpenID scope mapping and RSA signing certificate. It was tested on 2026.11.1.
2. From this directory, validate and import the native Blueprint. The helper
   streams it into a temporary directory in the server container, outside
   automatic discovery. It defaults to dry run. It does not supply a secret
   or change any existing user.
3. Check discovery, then validate and deploy the stack with its two IAM roles.

```sh
./blueprint --dry-run
./blueprint --apply
curl -fsS https://id.dabase.com/application/o/agentcore-echo/.well-known/openid-configuration
./stack validate
./stack deploy
./stack url
```

## Authenticate and test

This is a [machine-to-machine client](https://docs.goauthentik.io/add-secure-apps/providers/oauth2/machine_to_machine/).
Authentik generates and stores the confidential client's secret. On first use,
Authentik creates the service account `ak-AgentCore Echo Test-client_credentials`
under `goauthentik.io/apps/agentcore-echo`. An application policy restricts
access to this identity. There is no browser callback.

`./smoke` runs the test inside the Authentik server container on five, keeping
the secret there. It obtains a five-minute access token and presents it over
HTTPS to the gateway. The test requires anonymous rejection (HTTP 401 or 403),
exactly one tool from authenticated `tools/list`, and an exact echo from
`tools/call`. It prints no credentials. Use only non-sensitive test messages.

```sh
./smoke
```

To check just the anonymous request locally with Python 3, run

```sh
GATEWAY_URL="$(./stack url)" ANONYMOUS_ONLY=1 python3 smoke.py
```

For a local authenticated test, run `GATEWAY_URL="$(./stack url)" python3 smoke.py`
and enter the dedicated provider's client secret at the hidden prompt. Keep
secrets, tokens and `.envrc` out of Git, command arguments and logs. Avoid
shell tracing and verbose HTTP debugging.

For another MCP client, POST form fields `grant_type=client_credentials`,
`scope=openid`, `client_id=agentcore-echo-806486808434` and `client_secret`
to <https://id.dabase.com/application/o/token/>. Use the returned
`access_token` in the Authorization header as a Bearer token on each JSON-RPC
POST to the MCP URL. Send `Content-Type: application/json` and
`Accept: application/json, text/event-stream`. The [CUSTOM_JWT authorizer](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-create-api.html)
uses the per-provider discovery document above and requires the dedicated
client ID in `aud`. The issuer is `https://id.dabase.com/application/o/agentcore-echo/`.

## Tear down

1. Run `./stack delete` in the deployment region. It checks STS, deletes
   `authentik-echo` and waits for removal of the target, gateway, function and
   both roles. AWS usage charges can apply while using the gateway and Lambda.
2. In Authentik Admin, open **Applications → Applications** and verify the
   slug `agentcore-echo`. Remove its policy binding and the **AgentCore Echo Test**
   application. Check the deletion preview before confirming. Under **Providers**,
   delete only the associated provider with client ID `agentcore-echo-806486808434`
   if still present.
3. Remove the now-unused **AgentCore Echo Test service only** expression policy
   and only the generated service account named above, after checking its path
   and type. Leave shared signing keys, mappings, flows, users and other clients
   intact. No Blueprint file remains on the host.
