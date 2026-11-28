# GPU katmani (bu dizustunde NVIDIA GPU yok)

| Konu | Nerede calisirsin |
|---|---|
| GPU Operator, device plugin, `nvidia.com/gpu` kaynak istegi, MIG kaynak adlari, GPU zamanlama | **Yerel kind + fake-gpu-operator** (bu klasor) |
| CUDA, TensorRT, vLLM/Triton'u gercek GPU'da calistirma | **Google Colab / Kaggle** (ucretsiz T4) ya da **Developer Sandbox** |
| MIG profilleri (`nvidia-smi mig -lgip`), GPU Operator'un gercek kurulumu | Sadece A100/H100 sinifi kartta: kurumda ya da kiralik bulut GPU'sunda |

## Sahte GPU'lari kur (kind kumesi acikken)
```powershell
helm repo add fake-gpu-operator https://runai.jfrog.io/artifactory/api/helm/fake-gpu-operator-charts-prod --force-update
helm upgrade -i gpu-operator fake-gpu-operator/fake-gpu-operator -n gpu-operator --create-namespace -f platform\k8s\gpu\fake-gpu-values.yaml
# Tek dugumlu kumede dugum adi mlops-control-plane; -TwoNodes ile kurduysan mlops-worker
kubectl label node mlops-control-plane run.ai/simulated-gpu-node-pool=default --overwrite
kubectl get node mlops-control-plane -o jsonpath="{.status.allocatable}"   # nvidia.com/gpu: 4 gorunmeli
kubectl apply -n mlops -f platform\k8s\gpu\gpu-test-pod.yaml
```
Not: Chart surumleri degisebilir; hata alirsan https://github.com/run-ai/fake-gpu-operator README'sine bak.
Sahte operator bir "gercek GPU" vermez: pod zamanlanir ama icinde CUDA calismaz. Amac zamanlama,
kota, node secimi ve operator mantigini ogrenmek.

## vllm-gpu.yaml
Gercek GPU'lu bir kumede (kurum, Developer Sandbox'taki GPU ornekleri ya da kiralik bulut) vLLM'i
OpenAI uyumlu API olarak calistiran ornek. Gateway'deki `LLM_BACKEND_URL` bu servise yonlendirilir.
