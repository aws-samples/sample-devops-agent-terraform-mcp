# Spot ARM64 NodePool — Custom Karpenter node pool for ARM64 spot instances
# Uses the same node IAM role as the default Auto Mode NodeClass

# IAM Role for Spot ARM64 nodes — no permissions attached
# Nodes use the EKS Auto Mode managed role for actual AWS access;
# this role exists solely to satisfy the NodeClass spec.role requirement
resource "aws_iam_role" "spot_arm64_node" {
  name = "${var.name}-spot-arm64-node"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "SpotArm64NodeAssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
        Action = ["sts:AssumeRole", "sts:TagSession"]
      }
    ]
  })

  tags = local.tags
}

# NodeClass — defines the EC2 launch configuration for spot ARM64 nodes
# References the Auto Mode node role created by the EKS module
resource "kubernetes_manifest" "spot_arm64_nodeclass" {
  manifest = {
    apiVersion = "eks.amazonaws.com/v1"
    kind       = "NodeClass"
    metadata = {
      name = "spot-arm64-nodeclass"
    }
    spec = {
      role = module.eks.node_iam_role_name
      subnetSelectorTerms = [
        {
          tags = {
            "karpenter.sh/discovery" = var.name
          }
        }
      ]
      securityGroupSelectorTerms = [
        {
          tags = {
            "aws:eks:cluster-name" = var.name
          }
        }
      ]
      tags = {
        "karpenter.sh/discovery" = var.name
      }
    }
  }

  depends_on = [
    module.eks,
  ]
}

# NodePool — defines scheduling constraints and scaling behavior
resource "kubernetes_manifest" "spot_arm64_nodepool" {
  manifest = {
    apiVersion = "karpenter.sh/v1"
    kind       = "NodePool"
    metadata = {
      name = "spot-arm64-nodepool"
    }
    spec = {
      template = {
        spec = {
          nodeClassRef = {
            group = "eks.amazonaws.com"
            kind  = "NodeClass"
            name  = "spot-arm64-nodeclass"
          }
          requirements = [
            {
              key      = "eks.amazonaws.com/instance-category"
              operator = "In"
              values   = ["c", "m", "r"]
            },
            {
              key      = "eks.amazonaws.com/instance-cpu"
              operator = "In"
              values   = ["4", "8", "16", "32"]
            },
            {
              key      = "kubernetes.io/arch"
              operator = "In"
              values   = ["arm64"]
            },
            {
              key      = "karpenter.sh/capacity-type"
              operator = "In"
              values   = ["spot"]
            }
          ]
          taints = [
            {
              key    = "architecture"
              value  = "arm64"
              effect = "NoSchedule"
            }
          ]
        }
      }
      limits = {
        cpu = 1000
      }
      disruption = {
        consolidationPolicy = "WhenEmpty"
        consolidateAfter    = "30s"
      }
    }
  }

  depends_on = [
    kubernetes_manifest.spot_arm64_nodeclass
  ]
}

# Inflate deployment — triggers node provisioning for demo purposes
resource "kubernetes_manifest" "spot_arm64_deployment" {
  manifest = {
    apiVersion = "apps/v1"
    kind       = "Deployment"
    metadata = {
      name      = "inflate-spot-arm64"
      namespace = "default"
    }
    spec = {
      replicas = 2
      selector = {
        matchLabels = {
          app = "inflate-spot-arm64"
        }
      }
      template = {
        metadata = {
          labels = {
            app = "inflate-spot-arm64"
          }
        }
        spec = {
          containers = [
            {
              name            = "inflate"
              image           = "public.ecr.aws/eks-distro/kubernetes/pause:3.7"
              imagePullPolicy = "IfNotPresent"
              resources = {
                requests = {
                  cpu = "1"
                }
              }
            }
          ]
          nodeSelector = {
            "karpenter.sh/capacity-type" = "spot"
            "kubernetes.io/arch"         = "arm64"
          }
          tolerations = [
            {
              key    = "architecture"
              value  = "arm64"
              effect = "NoSchedule"
            }
          ]
        }
      }
    }
  }

  depends_on = [
    kubernetes_manifest.spot_arm64_nodepool
  ]
}
