# Katopu GenLab — ULTRA CHECKLIST

**Amaç:** Bu checklist, Katopu GenLab'i *hiper/ultra* seviyeye taşırken her adımı **kanıtla** kapatmak için tek kaynak (single source of truth) olarak kullanılır.

- **Durum legend:** ⬜ Açık · 🟧 Devam ediyor · ✅ Kapandı · ❌ Bloklandı
- **Kapatma kuralı:** Her ✅ maddesi için mutlaka *kanıt* bırakılır (test çıktısı, komut, dosya yolu, log, diff).

---

## Faz 0 — P0 kapıları

### P0.1 — Geriye uyum (compat layer)
- 🟧 **Entrypoint’ler korunuyor**: `apply_editspec`, `nl_to_editspec`, `run_intent` mevcut ve tek yürütücü akışına bağlandı.
  - **Kanıt:** `src/katopu_core/omega_engine.py` içinde fonksiyonlar + delegasyon.【F:src/katopu_core/omega_engine.py†L1-L420】
  - **Eksik:** `pytest -q` + smoke curl henüz çalıştırılamadı (env bağımlılığı eksik).

### P0.2 — EditSpec op canonical dict + normalize katmanı
- 🟧 **Legacy op → canonical dict dönüşümü** ve dict op doğrulaması eklendi.
  - **Kanıt:** `validate_editspec` dict op kabul ediyor, normalize helper Omega içinde.【F:src/katopu_shared/contract_utils.py†L82-L192】【F:src/katopu_core/omega_engine.py†L31-L210】
  - **Test:** `tests/test_editspec_normalize.py` eklendi; koşulmadı (fastapi bağımlılığı eksik).【F:tests/test_editspec_normalize.py†L1-L52】

### P0.3 — Policy allowlist parametrik testlerle kilitlenecek
- 🟧 **allow_ops** canonical op setini kapsıyor, insertion len `seq`/`insert` ile doğrulanıyor.
  - **Kanıt:** Policy evaluator `allow_op` seq/insert destekli.【F:src/katopu_policy/evaluator.py†L235-L320】
  - **Test:** insert-length guard testi eklendi (koşulmadı).【F:tests/test_editspec_normalize.py†L33-L52】

### P0.4 — Omega executor “tek yürütücü” (local_apply)
- 🟧 **Omega, `local_apply` üzerinden dict op’ları uyguluyor** (deletion/insertion/substitution/conditional_substitution dahil).
  - **Kanıt:** `apply_editspec` içinde `local_apply` kullanımı.【F:src/katopu_core/omega_engine.py†L181-L344】

### P0.5 — Mode tutarlılığı (strict vs lenient)
- 🟧 **/edit/apply mode propagation**: UI → API payload `mode` taşıyor, API spec.strict_mode fallback destekli.
  - **Kanıt:** UI payload ve API fallback mantığı.【F:ui/app.py†L431-L449】【F:api/app/main.py†L200-L244】

### P0.6 — Policy override merge
- 🟧 **Base + override merge**; tighten-only merge varsayılan, mutable=true ile gevşetme.
  - **Kanıt:** `PolicyEvaluator` merge kuralı ve info endpoint genişletildi.【F:src/katopu_policy/evaluator.py†L33-L218】【F:api/app/main.py†L128-L184】

### P0.7 — Telemetry & Policy Audit kablolama (sızıntısız)
- 🟧 **Telemetry/audit wiring** API + UI-local akışına bağlandı; sequence hash/len ve maskeli op içerir.
  - **Kanıt:** telemetry/audit emit ve maskleme logic’i.【F:src/katopu_core/omega_engine.py†L132-L344】【F:api/app/main.py†L88-L248】【F:ui/app.py†L347-L420】
  - **Eksik:** Log tail + grep kanıtı alınmadı.

### P0.8 — Diff/PDF regresyon: “kaçak karakter” anomalileri yok
- 🟧 **Bounded diff** window eklendi (PDF çıktısı için güvenli sınır).
  - **Kanıt:** bounded diff helper + kullanımı.【F:ui/app.py†L150-L210】

### P0.9 — E2E Docker
- ⬜ Docker e2e doğrulaması yapılmadı.

### P0.10 — Güvenlik raporu
- ✅ `SECURITY_REPORT.md` hazırlandı.
  - **Kanıt:** `SECURITY_REPORT.md`.【F:SECURITY_REPORT.md†L1-L120】

---

## Test kanıtları

- ❌ `pytest -q`
  - **Hata:** `ModuleNotFoundError: No module named 'fastapi'` (env bağımlılığı eksik). (Terminal çıktısı)

---

## İlerleme günlüğü (kısa)

- ✅ 2026-02-01: ULTRA CHECKLIST oluşturuldu.
- 🟧 2026-02-01: P0.x uygulanmaya başlandı; testler env bağımlılığı nedeniyle çalıştırılamadı.
