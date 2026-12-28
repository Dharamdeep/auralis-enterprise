#!/usr/bin/env bash
# Read-only look at the workshop account. Creates and changes nothing in AWS.
# Paste the workshop's CLI credentials into the same terminal first.
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER="" AWS_MAX_ATTEMPTS=2
if [ -z "${AWS_SESSION_TOKEN:-}" ]; then
  echo "STOP: paste the 4 export lines from the workshop page first, then run this again."; exit 1
fi
if ! command -v aws >/dev/null 2>&1; then
  [ "$(uname)" = Darwin ] || { echo "STOP: AWS CLI is missing."; exit 1; }
  # Unpack Amazon's official CLI into a private folder; no install, no password.
  d="$HOME/.auralis-aws"; mkdir -p "$d"
  if [ ! -x "$d/cli/aws-cli.pkg/Payload/aws-cli/aws" ]; then
    echo "Getting Amazon's AWS tool (about a minute)..."
    curl -fsS https://awscli.amazonaws.com/AWSCLIV2.pkg -o "$d/cli.pkg" && rm -rf "$d/cli" && pkgutil --expand-full "$d/cli.pkg" "$d/cli" \
      || { echo "STOP: could not get the AWS tool."; exit 1; }
  fi
  export PATH="$d/cli/aws-cli.pkg/Payload/aws-cli:$PATH"
fi
aws --version >/dev/null 2>&1 || { echo "STOP: the AWS tool did not start."; exit 1; }
# Hide account IDs so the output is safe to share.
try(){ echo "== $1"; shift; "$@" --cli-connect-timeout 10 --cli-read-timeout 20 2>&1 | sed -E 's/[0-9]{12}/ACCOUNT/g' | cut -c1-300 | head -25; }
echo "AURALIS WORKSHOP CHECK"
try "who am I" aws sts get-caller-identity --query Arn --output text
try "Connect instances" aws connect list-instances --query 'InstanceSummaryList[].[Id,InstanceAlias,InstanceStatus]' --output text
try "Lex bots" aws lexv2-models list-bots --query 'botSummaries[].[botId,botName,botStatus]' --output text
try "Lambda functions" aws lambda list-functions --query 'Functions[].[FunctionName,Runtime]' --output text
try "DynamoDB tables" aws dynamodb list-tables --query TableNames --output text
try "IAM roles" aws iam list-roles --query 'Roles[?!starts_with(Path,`/aws-service-role/`)].RoleName' --output text
try "Default network" aws ec2 describe-vpcs --query 'Vpcs[].[VpcId,IsDefault]' --output text
for t in t3.medium t3.large; do
  try "Server allowed: $t (dry run)" aws ec2 run-instances --dry-run --instance-type "$t" \
    --image-id resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64
done
echo "CHECK FINISHED - copy everything from AURALIS WORKSHOP CHECK to here"
