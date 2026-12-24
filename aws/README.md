# Amazon Connect sandbox integration — deployment pending
The code in lex_handler.py maps actual Lex V2-shaped chat inputs into the same HTTP orchestrator used by the local frontend. A local test exercises the full handler → API → durable synthetic provider path. It is not yet an AWS deployment.

## Zero-spend gate
Use only an eligible, temporary AWS-provided workshop sandbox that explicitly includes Connect, Lex, Lambda and any HTTPS bridge needed. Verify allowed services, region, expiration, and that the account is supplied by the lab, not billed to your personal account. See https://builder.aws.com/build/workshops. Do not provision against a personal paid account, enable billing, add a card, claim a number, or use an unapproved public tunnel. If Connect or networking is disallowed, stop and request a company-funded sandbox or an approved no-cost workshop. We have not verified that a particular available workshop grants all necessary permissions.

## Proposed configuration
1. In the workshop sandbox, use an existing Connect instance or create one only if explicitly permitted. Enable chat, not telephony. Use synthetic test customer data.
2. Create a Lex V2 English bot and Support intent with sample utterances for sync issues, "fixed", "yes offers", "no offers". Configure a dialog code hook for each intended turn; ensure fallback behavior and re-elicitation return to the hook.
3. Zip lex_handler.py and upload to a sandbox Lambda using Python 3.12 handler lex_handler.lambda_handler. Give only the required execution role. Set AURALIS_API_URL to an approved HTTPS backend origin, AURALIS_CONNECT_TOKEN to a unique high-entropy service credential; store out of source and rotate after session. The local browser endpoints are loopback-only. No public reverse proxy or cloud backend is currently deployed. If an approved HTTPS bridge cannot be arranged, stop here. Production should prefer private authenticated service communication, secret manager and IAM.
4. Attach Lambda to the Lex alias/locale, grant Lex invocation permission, build the locale and associate alias with Connect. Validate the real event and stable originating request ID; the handler fails closed when absent. Confirm that Lex loops reliably for multi-turn requests.
5. Create a chat flow with Get customer input referencing Lex. Route failure/unknown intent to a staffed test queue or explicit safe termination (no false specialist availability). Configure customer confirmation and consent turns. Test in Connect's own chat test interface.
6. Verify duplicate delivery, loss of acknowledgement, no-sale-after-failed-repair, revocation, and repeat contact handling. Capture sanitized CloudWatch and case IDs. Terminate resources per sandbox rules, revoke temporary secrets, delete synthetic artifacts. Never use real customer information.

AWS docs: https://docs.aws.amazon.com/lexv2/latest/dg/lambda-input-format.html and https://docs.aws.amazon.com/lexv2/latest/dg/contact-center-connect.html
