variable "name" {
  description = "Cluster name"
  default     = "state-demo-cluster"
  type        = string
}

variable "region" {
  description = "AWS region"
  default     = "us-east-1"
  type        = string
}

variable "eks_cluster_version" {
  description = "EKS cluster version"
  default     = "1.33"
  type        = string
}

variable "eks_vpc_id" {
  description = "VPC ID for the cluster"
  type        = string
}

variable "eks_vpc_subnets" {
  description = "Subnet IDs for the cluster"
  type        = list(string)
}

variable "devops_agent_role_arn" {
  description = "IAM role ARN for the DevOps Agent space to grant cluster access"
  type        = string
  default     = ""
}
