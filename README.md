# DevOps Agent + Terraform MCP Integration

Enables AWS DevOps Agent to detect infrastructure drift by comparing Terraform state against live AWS resources.

## Architecture

```
DevOps Agent → MCP (get_state_resources) → Lambda → S3 (tagged state buckets)
     │
     └→ Agent compares state attributes against live AWS/Kubernetes resources
```

## Structure

```
├── backend/    Step 1: S3 state bucket + DynamoDB lock table
├── cluster/    Step 2: EKS Auto Mode cluster (Terraform)
├── lambda/     Steps 3-4: MCP server Lambda code
└── README.md
```

## Quick Start

1. Deploy the state backend: `cd backend && terraform init && terraform apply`
2. Deploy the EKS cluster: `cd cluster && terraform init && terraform apply`
3. Deploy the Lambda: `cd lambda && zip deployment.zip app.py && aws lambda update-function-code ...`
4. Connect DevOps Agent to the Lambda Function URL
5. Create a drift detection skill in your agent space

See the [blog post](#) for detailed walkthrough.

## How It Works

- The Lambda discovers S3 buckets tagged `terraform-state=true`
- It reads all `.tfstate` files, strips noise, excludes non-verifiable resources
- DevOps Agent receives clean resource attributes and compares against live infrastructure
- Drift is surfaced during investigations automatically

## IAM Permissions

The Lambda needs only: `s3:ListAllMyBuckets`, `s3:GetBucketTagging`, `s3:GetObject`, `s3:ListBucket`
