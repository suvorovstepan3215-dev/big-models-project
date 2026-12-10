# Audit-логи эксперимента

Логи включены в репозиторий как воспроизводимое свидетельство прогонов. В каждом
`*.jsonl` — одна строка на claim/вариант с кандидатами retrieval, сырыми ответами
стадий, финальным ответом, usage и временем; в `*.manifest.json` — команда,
аргументы, модель, endpoint, SHA-256 входа/выхода, суммарный usage, `prompt_sha256`
и параметры. Логи не содержат API-ключей и токенов.

| Файл | Что это | Куда попали ответы |
|---|---|---|
| `baseline_postblind_baseline_20261210T184306Z.jsonl` (+ manifest) | **Финальный** baseline после разметки, 12 claims, полный текст статьи | `data/submission/llm_raw.jsonl`, `outputs/llm_raw_postblind.jsonl` |
| `agent_postblind_agent_20261210T184334Z.jsonl` (+ manifest) | **Финальный** прогон агента: retrieval → verification → self-check | `data/submission/agent_raw.jsonl`, `outputs/agent_raw_postblind.jsonl` |
| `agent_postblind_ablation_simple_20261210T184707Z.jsonl` (+ manifest) | **Финальный** ablation: только BM25 top-12, без табличной стадии | `outputs/agent_ablation_simple_postblind.jsonl` |
| `baseline_baseline_full_20261210T110042Z.jsonl` (+ manifest) | Ранний baseline (до финальной разметки); оставлен как история | `outputs/llm_raw.jsonl` |
| `agent_agent_main_20261210T110217Z.jsonl` (+ manifest) | Ранний основной прогон агента (до финальной разметки) | `outputs/agent_raw.jsonl` |
| `agent_ablation_simple3_20261210T113155Z.jsonl` (+ manifest) | Ранний ablation-прогон | `outputs/agent_ablation_simple.jsonl` |
| `agent_robustness_run1b_20261210T113435Z.jsonl` (+ manifest) | Устойчивость, повтор 1 (24 варианта) | `data/robustness/predictions.jsonl` |
| `agent_robustness_run2_20261210T113600Z.jsonl` (+ manifest) | Устойчивость, повтор 2 | `data/robustness/predictions_repeat2.jsonl` |
| `agent_robustness_run3_20261210T113714Z.jsonl` (+ manifest) | Устойчивость, повтор 3 | `data/robustness/predictions_repeat3.jsonl` |
| `pilot/agent_smoke_20261210T105810Z.*` | Пилотный прогон на одном claim до финальной версии промптов; в нём self-check исправил недопустимый вердикт `supported` | не входит в результаты (только как свидетельство отладки) |

Модель всех основных прогонов: `deepseek-flash` (DeepSeek-V4.1-Flash), endpoint
`https://api.deepseek.com/anthropic/v1/messages`, `temperature=0`.
`prompt_sha256` во всех основных манифестах совпадает с версиями промптов из
`reports/report.md` (Приложение A); пилотный прогон использовал более раннюю
версию промптов — поэтому его хэши отличаются.

Как перегенерировать отчёты по этим логам:

```bash
python scripts/analyze_results.py
python scripts/analyze_ablation.py
python scripts/analyze_robustness.py   # повторы подхватываются: data/robustness/predictions_repeat*.jsonl
```

`analyze_ablation.py` автоматически берёт новейший основной прогон агента
(`logs/agent_*_agent_*.jsonl`) и при отсутствии `outputs/agent_ablation_simple.jsonl`
подхватывает ablation-ответы из коммитнутого audit-лога, поэтому анализ
воспроизводится из чистого checkout без `outputs/`.
