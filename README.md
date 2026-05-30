# Terraform State MCP Server for Amazon DevOps Agent

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) server that enables [Amazon DevOps Agent](https://docs.aws.amazon.com/devops-agent/latest/userguide/what-is.html) to detect infrastructure drift by comparing Terraform state against live AWS and Kubernetes resources.

## Overview

Infrastructure drift — when live resources diverge from their Terraform-defined configuration — is a common root cause of incidents that is often overlooked during troubleshooting. This project gives DevOps Agent the ability to automatically retrieve Terraform state and compare it against live infrastructure as part of any investigation.

**Key capabilities:**

- Auto-discovers Terraform state files from S3 buckets tagged `terraform-state=true`
- Cleans and filters state data, excluding non-verifiable providers (null, local, random, tls)
- Handles large state files with automatic truncation and type-filtered retrieval
- Implements MCP protocol (JSON-RPC over HTTP) for seamless agent integration
- Deploys as a single AWS Lambda function with minimal IAM permissions

## Architecture

```
┌─────────────────┐        ┌──────────────────┐        ┌───────────────────────┐
│  DevOps Agent   │──MCP──▶│  Lambda Function │──S3───▶│  State Buckets        │
│                 │        │  (MCP Server)    │        │  (tagged terraform-   │
│  - Fetches live │        │                  │        │   state=true)         │
│    resources    │        │  - Discovers     │        │                       │
│  - Compares to  │        │    buckets       │        │  ┌─────────────────┐  │
│    state        │        │  - Reads .tfstate│        │  │ *.tfstate files │  │
│  - Reports      │        │  - Cleans attrs  │        │  └─────────────────┘  │
│    drift        │        │  - Returns JSON  │        │                       │
└─────────────────┘        └──────────────────┘        └───────────────────────┘
```

## Repository Structure

```
.
├── backend/          # Terraform: S3 state bucket + DynamoDB lock table
├── cluster/          # Terraform: Example EKS Auto Mode cluster
├── lambda/           # MCP server Lambda function (Python)
│   ├── app.py        # Lambda handler implementing MCP protocol
│   └── requirements.txt
└── devops-agent/     # Agent skill definition for drift detection
    ├── AGENTS.md     # Mandatory drift-check behavior rules
    └── SKILL.md      # Step-by-step drift detection procedure
```

## Prerequisites

- AWS CLI configured with appropriate credentials
- Terraform >= 1.0
- An S3 bucket for Terraform state tagged with `terraform-state: true`
- An Amazon DevOps Agent workspace

## Deployment

### Step 1: Deploy the State Backend

Creates an S3 bucket (with versioning and encryption) and DynamoDB lock table for Terraform state management.

```bash
cd backend
terraform init
terraform apply
```

> **Note:** Update the `bucket` name in `backend/backend.tf` to a globally unique name before applying.

### Step 2: Deploy the Example EKS Cluster (Optional)

Deploys an EKS Auto Mode cluster to demonstrate drift detection with Kubernetes resources.

```bash
cd cluster
terraform init
terraform apply
```

### Step 3: Deploy the MCP Server Lambda

```bash
cd lambda
zip deployment.zip app.py
aws lambda create-function \
  --function-name terraform-state-mcp-server \
  --runtime python3.12 \
  --handler app.handler \
  --zip-file fileb://deployment.zip \
  --role <YOUR_LAMBDA_EXECUTION_ROLE_ARN> \
  --timeout 30 \
  --memory-size 256
```

Enable a Function URL for the Lambda:

```bash
aws lambda create-function-url-config \
  --function-name terraform-state-mcp-server \
  --auth-type AWS_IAM
```

### Step 4: Connect DevOps Agent

1. Add the Lambda Function URL as an MCP server in your DevOps Agent workspace
2. Copy the contents of `devops-agent/AGENTS.md` into your agent's behavior rules
3. Copy the contents of `devops-agent/SKILL.md` as a skill definition

## Security

### Same-Account Access Model

The MCP server enforces a **same-account access model** as defense-in-depth. In addition to the Function URL's `AWS_IAM` authentication (SigV4), the Lambda validates that the caller's AWS account ID matches its own account. This means:

- ✅ DevOps Agent and the Lambda **must be deployed in the same AWS account**
- ❌ Cross-account invocations are rejected with `403 Unauthorized`
- ✅ If the Function URL auth type is accidentally set to `NONE`, the in-code check still rejects unauthenticated callers

This design requires no configuration — the Lambda automatically derives its own account ID from `context.invoked_function_arn`.

For cross-account scenarios, modify the authorization check in `lambda/app.py` to validate against a list of trusted account IDs.

## How It Works

1. **Discovery** — The Lambda uses the Resource Groups Tagging API to find all S3 buckets tagged `terraform-state=true`
2. **Retrieval** — It reads all `*.tfstate` files from discovered buckets, parsing the JSON state format
3. **Filtering** — Non-verifiable resources (null, local, random, tls providers) are excluded; null/empty attributes are stripped
4. **Response** — Clean resource data is returned via MCP protocol; if the payload exceeds 5 MB, a truncated response is returned with available resource types for filtered retrieval
5. **Comparison** — DevOps Agent compares returned state attributes against live resources (via AWS APIs and kubectl) and reports drift

## MCP Tool Reference

### `get_state_resources`

Retrieves Terraform-managed resources from auto-discovered state files.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `resource_type` | string | No | Filter results to a specific resource type (e.g., `aws_eks_cluster`) |

**Example request (all resources):**
```json
{
  "name": "get_state_resources",
  "arguments": {}
}
```

**Example request (filtered):**
```json
{
  "name": "get_state_resources",
  "arguments": {"resource_type": "aws_eks_cluster"}
}
```

**Response fields:**

| Field | Description |
|-------|-------------|
| `sources` | S3 paths to state files discovered |
| `total_resources` | Count of resources returned |
| `resource_types` | Unique resource types found |
| `resources` | Array of resource objects with `type`, `name`, `module`, `provider`, `source`, and `attributes` |
| `truncated` | (Only if true) Indicates response exceeded size limit |
| `available_types` | (Only if truncated) List of types available for filtered retrieval |

## IAM Permissions

The Lambda execution role requires minimal permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "tag:GetResources"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:ListBucket"
      ],
      "Resource": [
        "arn:aws:s3:::your-state-bucket-name",
        "arn:aws:s3:::your-state-bucket-name/*"
      ]
    }
  ]
}
```

## Tagging Convention

For state files to be discovered automatically, the S3 bucket must have the following tag:

| Key | Value |
|-----|-------|
| `terraform-state` | `true` |

Buckets without this tag are ignored.

## Common Drift Scenarios

| Scenario | Example | Detection |
|----------|---------|-----------|
| Manual `kubectl edit` | NodeClass role changed via `kubectl patch` | Compare `kubernetes_manifest` spec against live output |
| Console modification | Security group rules added via AWS Console | Compare `aws_security_group` against `ec2:DescribeSecurityGroups` |
| Out-of-band automation | Lambda env vars updated by CI/CD | Compare `aws_lambda_function` against `lambda:GetFunction` |
| Scaling events | ASG desired capacity changed | Compare `aws_autoscaling_group` against live API |

## Security

See [CONTRIBUTING](CONTRIBUTING.md#security-issue-notifications) for information on reporting security issues.

## License

This project is licensed under the MIT-0 License. See the [LICENSE](LICENSE) file.
