# GPU Kapasite Planı (G3)

Hesap aracı: `python src/gpu_capacity.py` (testleri: `tests/test_modules.py`).

## Formül
- **Ağırlıklar** = parametre × bayt (FP16 = 2, INT8 = 1, INT4 = 0,5)
- **KV cache** = 2 (K ve V) × katman × KV head × head boyutu × bayt × (eşzamanlı istek × bağlam uzunluğu)
- **Toplam** ≈ (ağırlık + KV cache) × 1,10 (CUDA bağlamı, aktivasyonlar, parçalanma)

## Hazır modeller (bağlam 4096, 8 eşzamanlı istek)
```
baglam=4096 token, eszamanli istek=8
model            dtype  agirlik     KV  toplam  A100 MIG
--------------------------------------------------------
Qwen2.5-0.5B     fp16       1.0    0.4     1.5  1g.10gb
Qwen2.5-0.5B     int8       0.5    0.4     1.0  1g.10gb
Qwen2.5-0.5B     int4       0.2    0.4     0.7  1g.10gb
Llama-3.1-8B     fp16      16.0    4.3    22.3  3g.40gb
Llama-3.1-8B     int8       8.0    4.3    13.5  2g.20gb
Llama-3.1-8B     int4       4.0    4.3     9.1  1g.10gb
Mistral-7B       fp16      14.4    4.3    20.6  3g.40gb
Mistral-7B       int8       7.2    4.3    12.6  2g.20gb
Mistral-7B       int4       3.6    4.3     8.7  1g.10gb
Llama-3.1-70B    fp16     140.0   10.7   165.8  2.1x tam GPU (tensor parallel)
Llama-3.1-70B    int8      70.0   10.7    88.8  1.1x tam GPU (tensor parallel)
Llama-3.1-70B    int4      35.0   10.7    50.3  7g.80gb
```

## Örnek senaryo: "8 küçük model + 1 adet 8B LLM, 16 eşzamanlı kullanıcı, p95 < 300 ms (ilk token)"
| İş yükü | İhtiyaç | Öneri |
|---|---|---|
| 8B LLM, FP16, 4096 bağlam, 16 eşzamanlı | ~27 GB (16 + 8,6 KV) × 1,1 | A100'de **3g.40gb** dilim. vLLM + prefix caching |
| Aynı LLM, INT8 | ~18 GB | **2g.20gb** (kalite/hız ölçülerek karar verilir) |
| 8 küçük model (sklearn/XGBoost/BERT-base) | her biri < 2 GB | İkinci GPU'da **7 × 1g.10gb** ya da CPU'da MLServer |
| Toplam | 2 × A100 80GB | GPU-1: 3g.40gb (LLM) + 2g.20gb (yedek ya da canary) + 2 × 1g.10gb · GPU-2: 7 × 1g.10gb |

**Kararlar ve gerekçeler**
- MIG, GPU'yu donanım düzeyinde ayırır: her dilimin belleği ve hesap birimleri ayrıdır, iş yükleri birbirinin gecikmesini bozmaz. Time-slicing ucuzdur ama izolasyon sağlamaz.
- KV cache, eşzamanlı istek ve bağlamla doğrusal büyür. Kapasiteyi çoğu zaman modelin ağırlıkları değil KV cache belirler.
- Bir model tek GPU'ya sığmıyorsa (70B FP16 ≈ 160 GB) tensor parallel ile 2–4 GPU'ya bölünür; o GPU'larda MIG kullanılmaz.
- Doğrulama: L6 yük testiyle TTFT, inter-token gecikme ve token/sn ölçülür; tablo ölçümle güncellenir.

**Bu projeden ölçüm (CPU, sandbox):** Qwen2.5-0.5B + vLLM CPU, 4 vCPU limit → sistem genelinde ~14 token/sn, 48 token'lık cevap ~6–7 sn (2 eşzamanlı). Aynı model tek bir 1g.10gb MIG diliminde yüzlerce token/sn verir. GPU'nun neden gerektiğinin somut kanıtı bu.
