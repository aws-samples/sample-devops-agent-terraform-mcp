Terraform State Drift Check

## Before You Start

**Stop.** Before you fetch any live resources or present any findings:
1. Have you retrieved Terraform state for the relevant resource types?
2. Do you have a plan to compare Terraform state against live resources?

If not, do that first. Drift is often the root cause of "obvious" issues.


Always check for Terraform state drift as part of any investigation, regardless of the suspected root cause. Drift is a common hidden contributor to incidents.

Quick Reference
Before presenting infrastructure findings to the user:

 Retrieve Terraform state for relevant resource types
 Compare Terraform state against live resources
 Include drift findings (or explicit "no drift detected") in response
 If resources aren't in Terraform state, note they may not be Terraform-managed
Workflow Variants
Variant A: Starting from Terraform State (Proactive Check)
Use this when beginning an investigation or proactively checking for drift:

Retrieve Terraform state
Fetch live resources to compare
Report drift findings
Variant B: Starting from Live Resources (Reactive Check)
Use this when you've already retrieved live resource state (via kubectl, use_aws, etc.):

Identify the resource types you've already fetched
Retrieve Terraform state for those types
Compare against the live data you already have
Report drift findings
Important: Regardless of which variant you use, you MUST compare Terraform state against live resources before presenting findings.

Procedure
Step 1: Retrieve Terraform State
Call terraform-mcp-server_get_state_resources with no arguments to retrieve all resources from auto-discovered state files:

{
  "name": "terraform-mcp-server_get_state_resources",
  "arguments": {}
}
The tool auto-discovers S3 buckets tagged with terraform-state: true and reads all *.tfstate files within them.

Handling truncated responses: If the response contains "truncated": true, the state is too large to return at once. Use the available_types array to call again with specific resource types:

{
  "name": "terraform-mcp-server_get_state_resources",
  "arguments": {"resource_type": "aws_eks_cluster"}
}
Iterate over each type relevant to your investigation.

Response structure:

sources — list of S3 paths to state files discovered
total_resources — count of resources in state
resource_types — list of unique resource types found
resources — array of resource objects with type, name, module, provider, source, and attributes
Excluded providers: Resources from hashicorp/null, hashicorp/local, hashicorp/random, and hashicorp/tls are automatically filtered out (non-verifiable).

Step 2: Compare Against Live Resources
This is the critical step. For each resource in Terraform state, fetch the live resource and compare.

Important: Reading the state file alone is NOT drift detection. You must compare against live resources.

Tool Usage
Use the use_aws tool to make AWS API calls. For example:

use_aws(service_name="ec2", operation_name="describe_instances", parameters={...}, aws_region="us-east-1")
use_aws(service_name="lambda", operation_name="get_function", parameters={...}, aws_region="us-east-1")
use_aws(service_name="rds", operation_name="describe_db_instances", parameters={...}, aws_region="us-east-1")
Use use_kubectl to fetch Kubernetes resources:

use_kubectl(args=["get", "nodeclass", "<name>", "-o", "yaml"], cluster_name="...", aws_account_id="...", aws_region="...")
AWS Resources (aws_*)
Use the appropriate AWS API to describe the live resource:

Resource Type    AWS API Call
aws_iam_role    iam:GetRole, iam:ListAttachedRolePolicies
aws_iam_policy    iam:GetPolicy, iam:GetPolicyVersion
aws_eks_cluster    eks:DescribeCluster
aws_eks_access_entry    eks:DescribeAccessEntry
aws_eks_node_group    eks:DescribeNodegroup
aws_instance    ec2:DescribeInstances
aws_security_group    ec2:DescribeSecurityGroups
aws_vpc    ec2:DescribeVpcs
aws_subnet    ec2:DescribeSubnets
aws_lambda_function    lambda:GetFunction
aws_db_instance    rds:DescribeDBInstances
aws_db_cluster    rds:DescribeDBClusters
aws_s3_bucket    s3:GetBucketTagging, s3:GetBucketVersioning, etc.
aws_dynamodb_table    dynamodb:DescribeTable
aws_cloudfront_distribution    cloudfront:GetDistribution
aws_ecs_cluster    ecs:DescribeClusters
aws_ecs_service    ecs:DescribeServices
aws_autoscaling_group    autoscaling:DescribeAutoScalingGroups
aws_lb    elbv2:DescribeLoadBalancers
aws_lb_target_group    elbv2:DescribeTargetGroups
aws_route53_zone    route53:GetHostedZone
aws_sqs_queue    sqs:GetQueueAttributes
aws_sns_topic    sns:GetTopicAttributes
Compare key attributes between Terraform state and live AWS response.

Kubernetes Resources (kubernetes_manifest)
This is a common source of missed drift. Kubernetes manifests can be modified via kubectl without Terraform knowing.

Extract the apiVersion, kind, and metadata.name from Terraform state
Use kubectl get <kind> <name> -o yaml to fetch the live resource
Compare critical spec fields:
For NodeClass: spec.role, spec.subnetSelectorTerms, spec.securityGroupSelectorTerms
For NodePool: spec.template.spec.nodeClassRef, spec.limits, spec.requirements
For Deployment: spec.replicas, spec.template.spec.containers[*].image
For Service: spec.type, spec.ports, spec.selector
For ConfigMap: data keys and values
For Secret: data keys (not values, for security)
Other Resources
For resources not covered above, identify the appropriate API or CLI to fetch live state and compare relevant attributes.

Step 3: Record Drift Findings
For each resource where live state differs from Terraform state:

Field    Value
Resource    <type>.<name> (e.g., kubernetes_manifest.spot_arm64_nodeclass)
Attribute    The specific field that drifted (e.g., spec.role)
Expected (Terraform)    Value from Terraform state
Actual (Live)    Value from live resource
Impact    How this drift might affect the system
Step 4: Aggregate Results
Compile a summary:

State files checked (from sources in response)
Total resources checked
Total resources with drift detected
Per-resource breakdown of drift findings
Do NOT report "no drift detected" unless you have actually compared Terraform state against live resources.

Interpreting Results
No drift detected — You have confirmed that live resources match Terraform state. Document the resources you compared.
Drift detected — Correlate drifted resources with the incident timeline. Include in findings:
Which resources drifted and how
Whether drift contributed to or caused the incident
Recommended remediation:
terraform apply to revert live resources to match state
terraform import or state manipulation if live state is correct
Manual fix if immediate action is needed
Resource not in Terraform state — The resource may not be Terraform-managed. Note this explicitly so the user knows drift detection doesn't apply to that resource.
Common Drift Scenarios
Scenario    Example    Detection Method
Manual kubectl edit    NodeClass role changed via kubectl patch    Compare kubernetes_manifest spec against kubectl get output
Console modification    Security group rules added via AWS Console    Compare aws_security_group rules against ec2:DescribeSecurityGroups
Out-of-band automation    Lambda env vars updated by CI/CD    Compare aws_lambda_function config against lambda:GetFunction
Scaling events    ASG desired capacity changed    Compare aws_autoscaling_group against autoscaling:DescribeAutoScalingGroups
Manual RDS changes    Parameter group modified via Console    Compare aws_db_instance against rds:DescribeDBInstances
VPC modifications    Subnet CIDR or tags changed    Compare aws_subnet against ec2:DescribeSubnets
Tagging Convention
For state files to be discovered, the S3 bucket must have the tag:

Key: terraform-state
Value: true
Buckets without this tag will not be checked.


## Common Mistakes

| Mistake | Why It Happens | How to Avoid |
|---------|----------------|--------------|
| Presenting live resource errors without checking Terraform | The error message seems like the "answer" | Always compare to Terraform state first — the error may be a symptom, not the cause |
| Only checking Terraform state for AWS resources | Kubernetes manifests are often forgotten | `kubernetes_manifest` resources drift frequently — always include them |
| Skipping drift check because "it's obviously a permissions issue" | Symptoms can be misleading | Drift can cause permission errors (e.g., wrong IAM role in NodeClass) |
