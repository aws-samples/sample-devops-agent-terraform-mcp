module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.24"

  cluster_name    = var.name
  cluster_version = var.eks_cluster_version

  enable_cluster_creator_admin_permissions = true
  cluster_endpoint_public_access           = false
  cluster_endpoint_private_access          = true

  vpc_id     = var.eks_vpc_id
  subnet_ids = var.eks_vpc_subnets

  cluster_compute_config = {
    enabled    = true
    node_pools = ["general-purpose"]
  }

  tags = local.tags
}

# Subnet tags for Karpenter NodeClass subnet discovery
resource "aws_ec2_tag" "subnet_karpenter_discovery" {
  for_each = toset(var.eks_vpc_subnets)

  resource_id = each.value
  key         = "karpenter.sh/discovery"
  value       = var.name
}

output "configure_kubectl" {
  description = "Configure kubectl"
  value       = "aws eks --region ${var.region} update-kubeconfig --name ${module.eks.cluster_name}"
}

# DevOps Agent Access Entry
resource "aws_eks_access_entry" "devops_agent" {
  cluster_name  = module.eks.cluster_name
  principal_arn = var.devops_agent_role_arn
  type          = "STANDARD"
}

resource "aws_eks_access_policy_association" "devops_agent" {
  cluster_name  = module.eks.cluster_name
  principal_arn = aws_eks_access_entry.devops_agent.principal_arn
  policy_arn    = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSAdminViewPolicy"

  access_scope {
    type = "cluster"
  }
}
