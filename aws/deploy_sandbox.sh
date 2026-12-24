#!/usr/bin/env bash
# Run ONLY inside an explicitly free, temporary workshop account.
# Default: no provisioning. Requires a workshop-provided Lambda execution role.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 aws/build_package.py
if [[ "${1:-}" != "--apply" ]]; then
  echo "Package ready. No AWS changes made. See aws/README.md."
  exit 0
fi
: "${SANDBOX_ACCOUNT_ID:?Set the exact 12-digit workshop account ID}"
: "${SANDBOX_REGION:?Set the workshop region}"
: "${SANDBOX_LAMBDA_ROLE_ARN:?Use the workshop-provided role ARN}"
: "${CONFIRM_FREE_WORKSHOP:?Set YES only for a verified free, workshop-provided account}"
[[ "$CONFIRM_FREE_WORKSHOP" == "YES" ]] || { echo "Refusing paid/personal account"; exit 1; }
[[ "$SANDBOX_ACCOUNT_ID" =~ ^[0-9]{12}$ ]] || exit 1
[[ "$SANDBOX_LAMBDA_ROLE_ARN" == "arn:aws:iam::$SANDBOX_ACCOUNT_ID:role/"* ]] || exit 1
export AWS_DEFAULT_REGION="$SANDBOX_REGION"
actual=$(aws sts get-caller-identity --query Account --output text)
[[ "$actual" == "$SANDBOX_ACCOUNT_ID" ]] || { echo "Wrong account; stopped."; exit 1; }
table="auralis-enterprise-demo"
fn="auralis-enterprise-lex"
# Read first; existing resources must be verified/created by this session.
if aws dynamodb describe-table --table-name "$table" >/dev/null 2>&1; then
  echo "Table exists. Verify ownership and schema manually; stopping instead of overwriting."
  exit 1
fi
if aws lambda get-function --function-name "$fn" >/dev/null 2>&1; then
  echo "Function exists. Verify ownership manually; stopping instead of overwriting."
  exit 1
fi
aws dynamodb create-table --table-name "$table" --attribute-definitions AttributeName=pk,AttributeType=S \
  --key-schema AttributeName=pk,KeyType=HASH --billing-mode PAY_PER_REQUEST \
  --tags Key=Project,Value=auralis-enterprise-demo --query TableDescription.TableArn
aws dynamodb wait table-exists --table-name "$table"
aws lambda create-function --function-name "$fn" --runtime python3.12 --handler lex_handler.lambda_handler \
  --role "$SANDBOX_LAMBDA_ROLE_ARN" --zip-file fileb://dist/auralis-lex.zip \
  --timeout 12 --memory-size 256 --environment "Variables={AURALIS_TABLE=$table,AURALIS_DEMO_FAULTS=1,BRAND_PACK=default}" \
  --tags Project=auralis-enterprise-demo --query FunctionArn
aws lambda wait function-active-v2 --function-name "$fn"
echo "Created table and function only. Verify role permissions, invoke test event, then configure Lex/Connect manually."
