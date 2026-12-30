# Bulut AI Servisleri Eşleme Tablosu (M2)

Bu projede OpenShift AI üzerinde yaptığımız her adımın dört büyük platformdaki karşılığı. Mülakatta sorulacak "Bunu SageMaker'da / Huawei Cloud'da nasıl yaparsın?" sorusunun cevabı burada.

| Yetenek | Bu proje (OpenShift AI) | AWS SageMaker | Azure ML | GCP Vertex AI | Huawei ModelArts |
|---|---|---|---|---|---|
| Geliştirme ortamı | Workbench (Jupyter) | Studio / Notebook | Compute instance | Workbench | Notebook (DevEnviron) |
| Deney takibi | MLflow | SageMaker Experiments / MLflow | MLflow (yerleşik) | Vertex Experiments | Training jobs + MLflow |
| Model kaydı | MLflow Registry / Model Registry | Model Registry | Model registry | Model Registry | AI Application yönetimi |
| Eğitim işi | Job / Data Science Pipelines | Training Job | Command job | Custom training job | Training job |
| Pipeline (CT) | Kubeflow Pipelines (`pipelines/`) | SageMaker Pipelines | Azure ML pipelines | Vertex Pipelines (KFP) | Workflow |
| Online sunum | KServe (MLServer, vLLM) | Real-time endpoint | Managed online endpoint | Online prediction endpoint | Real-time service |
| Batch sunum | Job | Batch Transform | Batch endpoint | Batch prediction | Batch service |
| LLM sunumu | vLLM ServingRuntime | JumpStart / LMI (vLLM) | Model catalog (MaaS/MaaP) | Model Garden (vLLM) | MaaS / Pangu |
| Model izleme / drift | `src/drift.py` + Prometheus | Model Monitor | Model monitoring | Model Monitoring | Model evaluation/monitoring |
| Depo | S3 (rclone/MinIO) + PVC | S3 | Blob Storage | GCS | OBS |
| Kimlik / gizli bilgi | Secret + ServiceAccount | IAM role | Managed identity + Key Vault | Service account + Secret Manager | IAM agency + DEW |
| Hızlandırıcı | NVIDIA GPU (MIG) | GPU / Inferentia / Trainium | GPU (ND/NC serisi) | GPU / TPU | GPU / **Ascend NPU** |

## Ascend (Huawei) ↔ NVIDIA kavram eşlemesi
| NVIDIA | Huawei Ascend |
|---|---|
| CUDA | CANN (Compute Architecture for Neural Networks) |
| cuDNN / TensorRT | CANN operator kütüphaneleri, ATC (model dönüştürücü, `.om` formatı) |
| PyTorch + CUDA | PyTorch + `torch_npu` eklentisi / MindSpore |
| NVIDIA GPU Operator (K8s) | Ascend Device Plugin (`huawei.com/Ascend910`) |
| `nvidia-smi` / DCGM | `npu-smi` / Ascend telemetry |
| vLLM (CUDA) | vLLM-Ascend eklentisi / MindIE |

## Taşıma notları (OpenShift AI → bulut)
- Model formatı (joblib/ONNX/safetensors) ve container imajı taşınabilir. Değişen katman kimlik, depo ve endpoint API'si.
- Gateway (`platform/gateway`) bulutta da aynı kalır: sadece `backends` / `v2_backends` / `llm.url` adresleri değişir. Hibrit topolojide tek giriş noktası olur.
- KServe V2 / Open Inference Protocol'u konuşan sunucular (MLServer, Triton) bulut endpoint'lerinde de kullanılabildiği için istemci kodu değişmez.
