#!/usr/bin/env bash
# Apply infra/aws for real, but against a local AWS emulator (moto): apply, plan again, destroy.
# It proves that the resources fit together. It does not prove that AWS accepts every value.
# Runs inside the tools image. AWS_ENDPOINT_URL is the emulator.
set -euo pipefail
: "${AWS_ENDPOINT_URL:?}"
environment=${1:-staging}
export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test TF_IN_AUTOMATION=1 TF_INPUT=0

work=$(mktemp -d)
cp "$(dirname "$0")"/../infra/aws/*.tf "$(dirname "$0")"/../infra/aws/.terraform.lock.hcl "$work"
cd "$work"
cat >lab_override.tf <<'EOF'
provider "aws" {
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  s3_use_path_style           = true
}
# The emulator does not return the security group that EKS creates for the cluster.
resource "aws_vpc_security_group_ingress_rule" "data" {
  referenced_security_group_id = aws_default_security_group.unused.id
}
EOF
variables=(-var "environment=$environment" -var 'admin_cidrs=["203.0.113.0/24"]')

curl -f --retry 30 --retry-connrefused --retry-delay 1 -s -o /dev/null "$AWS_ENDPOINT_URL/moto-api/"
terraform init >/dev/null
terraform apply -auto-approve -no-color "${variables[@]}" | grep -E '^(Apply|Error|cluster_name)'
# The emulator does not keep every attribute, so these resources always show a difference. Any other is a mistake.
known='^(aws_db_parameter_group\.main|aws_eks_node_group\.main|aws_s3_bucket\.backups|aws_vpc_security_group_ingress_rule\.data\[.*)$'
terraform plan -out=second.tfplan "${variables[@]}" >/dev/null
changes=$(terraform show -json second.tfplan | jq -r '.resource_changes[] | select(.change.actions != ["no-op"]) | .address')
if unexpected=$(grep -Ev "$known" <<<"$changes" | grep .); then
  echo "a second plan changes: $unexpected" >&2
  exit 1
fi
echo "ok  the second plan only has the known gaps of the emulator ($(grep -c . <<<"$changes"))"

if [[ $environment == production ]]; then
  # The database is protected, so destroying production must fail. The emulator is thrown away with its container.
  if terraform destroy -auto-approve "${variables[@]}" >destroy.log 2>&1; then
    echo "production was destroyed: deletion protection is missing" >&2
    exit 1
  fi
  grep -q 'deleting RDS DB Instance' destroy.log || { tail -20 destroy.log >&2; exit 1; }
  echo "ok  production refuses to be destroyed"
else
  terraform destroy -auto-approve -no-color "${variables[@]}" | grep -E '^(Destroy|Error)'
fi
