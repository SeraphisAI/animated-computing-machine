# SECURITY_REPORT.md

## 1) Secrets taraması
- **Komut:** `rg -n "AKIA|SECRET|PASSWORD|API_KEY" -S .`
- **Sonuç:** Kodu içinde gerçek secret değeri bulunmadı; yalnızca env var isimleri ve test ayarları görüldü (ör. `KATOPU_API_KEY`).

## 2) Bağımlılık özeti (pyproject)
- **Uygulama bağımlılıkları:** `fastapi`, `pydantic`, `requests`, `streamlit`, `httpx`.
- **Not:** `pytest` testleri FastAPI eksikliği nedeniyle çalıştırılamadı; ortamda paket kurulumunu doğrulamak gerekir.

## 3) Log/telemetry sızıntı kontrolü
- Telemetry/audit event’leri **sequence hash/len** ve **maskeli op** içerir; ham sequence yazılmaz.
- **Doğrulama noktaları:**
  - `src/katopu_core/omega_engine.py` içinde `_audit_event` + `_mask_op` kullanımı.
  - `src/katopu_privacy/mask.py` mask fonksiyonları.

## 4) Risk notları
- **Paket kurulum durumu belirsiz:** Test ortamında `fastapi` eksik → CI/runner için `pip install -r requirements-dev.txt` veya `pip install -e .` önerilir.
- **Policy override:** `KATOPU_POLICY_MUTABLE=true` açılırsa gevşetici override mümkün; prod ortamında varsayılan `false` kalmalı.

