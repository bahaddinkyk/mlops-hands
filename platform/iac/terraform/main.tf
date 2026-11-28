# Kod olarak altyapi: kind kumesi + metrics-server + (istege bagli) sahte GPU operatoru.
# Calistir (E:\mlops-hands\platform\iac\terraform icinde):
#   terraform init
#   terraform apply            # kumeyi kurar
#   terraform destroy          # her seyi siler
# Not: scripts\platform-up.ps1 ayni isi kubectl/helm ile yapar. Ikisini AYNI ANDA kullanma;
# biri ile kurdugunu digeriyle yonetme (alistirma I1: farki gozlemle).

terraform {
  required_version = ">= 1.6"
  required_providers {
    kind = {
      source  = "tehcyx/kind"
      version = ">= 0.6"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.17"
    }
  }
}

variable "cluster_name" {
  type    = string
  default = "mlops-tf"
}

variable "enable_fake_gpu" {
  type    = bool
  default = true
}

resource "kind_cluster" "this" {
  name           = var.cluster_name
  wait_for_ready = true

  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"

    node {
      role = "control-plane"
    }
    node {
      role   = "worker"
      labels = { "run.ai/simulated-gpu-node-pool" = "default" }
    }
  }
}

provider "helm" {
  kubernetes {
    host                   = kind_cluster.this.endpoint
    client_certificate     = kind_cluster.this.client_certificate
    client_key             = kind_cluster.this.client_key
    cluster_ca_certificate = kind_cluster.this.cluster_ca_certificate
  }
}

resource "helm_release" "metrics_server" {
  name       = "metrics-server"
  repository = "https://kubernetes-sigs.github.io/metrics-server/"
  chart      = "metrics-server"
  namespace  = "kube-system"
  set {
    name  = "args[0]"
    value = "--kubelet-insecure-tls"
  }
}

resource "helm_release" "fake_gpu" {
  count            = var.enable_fake_gpu ? 1 : 0
  name             = "gpu-operator"
  repository       = "https://runai.jfrog.io/artifactory/api/helm/fake-gpu-operator-charts-prod"
  chart            = "fake-gpu-operator"
  namespace        = "gpu-operator"
  create_namespace = true
  values           = [file("${path.module}/../../k8s/gpu/fake-gpu-values.yaml")]
}

output "kubeconfig_path" {
  value = kind_cluster.this.kubeconfig_path
}
