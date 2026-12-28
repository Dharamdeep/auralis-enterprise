# Free AWS workshop: deployment runbook
The cloud path packages Lex adapter + shared Auralis policy / verification contract + actual CX Growth scoring into one Lambda. DynamoDB stores a durable session/case ledger and a separate synthetic provider receipt. No public tunnel, API Gateway, personal account, real customer data, or external server is needed. By default the cloud CDP is a synthetic profile in DynamoDB. Set the Unomi variables in section 2a to use live Apache Unomi instead. Genesis remains local and review-only.

## 0. Stop/go gate
Use the free **Getting started with Amazon Connect Customer** workshop at https://builder.aws.com/build/workshops. Start only when ready. The environment expires after 8 hours. Verify workshop-provided account ID, region, permissions, existing resources, and Lambda execution role. If services are denied, stop and use the local demo. Never switch to a personal account or enter payment details. AWS may limit the scope of workshop roles. No deployment was executed during local development.

## 1. Build before activating
From repo root: `python3 aws/build_package.py` creates `dist/auralis-lex.zip`. This package supports the native Lambda Python 3.12 runtime (boto3 is included in Lambda). It contains the original license notices. `bash aws/deploy_sandbox.sh` without --apply only builds the ZIP. Repeat safely.

## 2. Provision table and Lambda (only inside verified free sandbox)
Preferred: use the workshop's existing table/role if compatible. Otherwise create DynamoDB table `auralis-enterprise-demo`, partition key `pk` (String), on-demand; no streams, secondary indexes, or backup. Create a Python 3.12 Lambda called `auralis-enterprise-lex`, upload ZIP, handler `lex_handler.lambda_handler`, 256 MB, 25-sec timeout. Set:
- AURALIS_TABLE = actual table name
- AURALIS_DEMO_FAULTS = 1 (synthetic demo only)
- BRAND_PACK = default

Lambda role must permit dynamodb:GetItem and dynamodb:PutItem on the exact table ARN, and basic Lambda logging. Use the workshop-provided role; do not broaden IAM or bypass workshop restrictions. Verify role has correct table permissions. A deploy script is available if CloudShell and CLI are allowed:
```bash
export SANDBOX_ACCOUNT_ID=<verified-workshop-account-id>
export SANDBOX_REGION=<workshop-region>
export SANDBOX_LAMBDA_ROLE_ARN=<workshop-provided-role-arn>
export CONFIRM_FREE_WORKSHOP=YES
bash aws/deploy_sandbox.sh --apply
```
The script checks account ID and refuses to overwrite existing resources. It provisions only DynamoDB/Lambda; it does not grant IAM privileges or configure the bot. If it partially fails, inspect the resources and finish manually rather than blindly rerun.

## 2a. Connect the Lambda to Apache Unomi (optional)
Lambda needs a network route to Unomi; a laptop's 127.0.0.1 will not work. Run Unomi inside the same account, reachable only from the Lambda's security group, or behind HTTPS. Change the default karaf password first. Then set:
- CUSTOMER_PLATFORM = unomi
- UNOMI_URL, UNOMI_USER, UNOMI_PASSWORD
- UNOMI_PRIVATE_NETWORK = 1 only for plain HTTP inside a private network

There is no fallback: if Unomi cannot be read, no repair runs and the customer is sent to a specialist. In the contact flow, set the Lex session attribute `auralisCustomerId` to a synthetic customer key so a second chat finds the same profile. A Lambda in a VPC also needs a DynamoDB gateway endpoint.

Check the link without Connect or Lex: `PYTHONPATH=backend python scripts/e2e_connect_unomi.py`, with the packaged Lambda in the AWS Lambda runtime image, DynamoDB Local and the Compose Unomi. This passed locally; the same path through live Amazon Connect has not been run yet.

## 3. Prove Lambda before Lex
Use the Lambda console Test tab and paste lex_test_event.json. Expect a verified reply and auralisTurn=1. Run same event twice: expect duplicate delivery ignored. Inspect DynamoDB: session and provider rows, one effect. Check CloudWatch sanitized logs, never upload secrets. Use a new sessionId if re-running the full journey. No real enterprise tool is called. AURALIS_PAUSE_WRITES=1 blocks new synthetic execution. 

## 4. Lex V2 configuration
Use the workshop's bot or create AuralisSupport (en_US). Add intents listed in lex_intents.json, using the sample utterances. Enable dialog code hook at initial response for each, set alias locale Lambda hook, and grant Lex invocation permission restricted to the actual bot alias (console can do this). Build bot, use Test Bot. Walk through sync broken → fixed → yes offers → no offers. Verify the Lex version passes sessionAttributes across intents: auralisTurn increments each turn. OriginatingRequestId can identify a conversation rather than a turn; the handler uses the session and counter for idempotency. Test the actual event shape; missing stable origin fails closed. If Lex doesn't invoke the hook or loop, fix bot configuration before Connect.

## 5. Amazon Connect
In the workshop Connect instance, associate Lex V2 bot alias. Create a dedicated chat flow with Get customer input → bot alias. In failure/catch-all paths, transfer to a staffed test queue if available, otherwise play a safe text message and end. Do not imply a human is available if the queue isn't staffed. Publish the flow and use the Connect chat test feature. No phone numbers or voice services. Test five separate chats:
1. sync broken → fixed → yes offers (may be holdout; no actual transaction)
2. sync broken → fixed → no offers
3. demo lost acknowledgement → fixed (one provider effect)
4. demo conflicting verification (handoff; no offer)
5. sync broken → not fixed (handoff; no offer)
Capture chat, Lex, Lambda and DynamoDB case evidence without secrets, real customer data or account details. Export flow JSON and bot definition if permitted. Record a real capture only after all necessary live checks succeed; no simulation represented as live.

## 6. Recreate Tuesday
Retain ZIP, exact console choices, exported configs, sanitized proof outside the sandbox. Resource IDs change in new sessions. Re-check roles and region, recreate table/function, wire bot alias and flow. Request a new free sandbox only after quota reset; allow time before leadership. Never rely on session persistence beyond 8 hours.

Official references:
- https://docs.aws.amazon.com/lexv2/latest/dg/lambda-input-format.html
- https://docs.aws.amazon.com/lexv2/latest/dg/lambda.html
- https://docs.aws.amazon.com/lexv2/latest/dg/contact-center-connect.html
