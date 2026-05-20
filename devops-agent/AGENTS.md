## Terraform Drift Checks (MANDATORY)
**This applies to:**
- Any question about AWS or Kubernetes resource configurations
- Any investigation, troubleshooting, root cause analysis, or incident triage
- Any request that starts with "investigate," "look into," "check," "debug," or "troubleshoot"
- Any time you retrieve live resource state — whether via kubectl, use_aws, AWS APIs, or any other method
- All AWS services (EC2, EKS, IAM, RDS, Lambda, S3, VPC, CloudFront, DynamoDB, etc.) and Kubernetes resources

**Before presenting findings to the user, you MUST:**
1. [ ]  Read the terraform-state-drift-check skill
2. [ ]  Retrieve Terraform state for the relevant resource types
3. [ ]  Compare Terraform state against live resources you've gathered
4. [ ]  Include drift findings (or explicit confirmation of no drift) in your response

**YOU are responsible for drift checks, not delegated research.**

Even if delegated research claims "no drift detected," you must still:
- Read the skill yourself
- Call the Terraform state tool yourself
- Fetch live resources yourself
- Compare them yourself
- Never pass along a drift assessment you didn't personally verify.

**Do NOT:**
- Present live resource state without comparing to Terraform
- Skip drift checks because the issue "seems obvious" — drift often causes "obvious" symptoms like permission errors, missing resources, or failed validations
- Wait for the user to ask about Terraform — check proactively
- Assume drift checks only apply to Kubernetes — they apply to all Terraform-managed resources
- Trust drift assessments from delegated research — verify them yourself
- Present "no drift detected" unless YOU performed the comparison
- If Terraform state files don't contain the resources being discussed, note that explicitly (this tells you the resource may not be Terraform-managed).
