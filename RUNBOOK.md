# RUNBOOK: как воспроизвести проект с нуля

Этот файл — единая шпаргалка команд. Все пути — от корня репозитория.
Модель: **DeepSeek 4.1 Flash** (`deepseek-flash`) через DeepSeek Messages API
(`https://api.deepseek.com/anthropic`), `temperature=0`.

## 0. Требования

- Python 3.12;
- зависимости из `requirements.txt`;
- для повторного извлечения PDF — PyMuPDF (`requirements.txt`), но для анализа
  уже извлечённых JSON он не нужен;
- для запуска моделей — `LLM_API_KEY` в окружении (токен аккаунта Harness;
  никогда не коммитить). Для анализа и валидации ключ не нужен.

## 1. Установка и базовая проверка

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

Ожидаемо: `20 passed`.

## 2. Валидация данных

```bash
python scripts/validate.py --kind paper --path data/papers/CTBENCH_2025.json
python scripts/validate.py --kind paper --path data/papers/OODROBUSTBENCH_2024.json
python scripts/validate.py --kind input --path data/submission/inputs.jsonl
python scripts/validate.py --kind prediction --path data/submission/llm_raw.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind prediction --path data/submission/agent_raw.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/manual.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/llm_corrected.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/agent_corrected.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/final_annotations.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind review --path data/submission/reviews.jsonl
python scripts/check_submission.py --data-dir data/submission
```

Последняя команда ожидаемо печатает:

```text
Submission OK: 12 claims, 2 papers, all required files complete.
```

## 3. Переменные окружения для моделей

Linux/macOS:

```bash
export LLM_BACKEND=deepseek
export LLM_BASE_URL=https://api.deepseek.com/anthropic
export LLM_MODEL=deepseek-flash
export LLM_API_KEY=<токен аккаунта Harness>
export LLM_TIMEOUT_SECONDS=300
export LLM_MAX_TOKENS=6000
export LLM_USER_ID=sciaudit-project
```

Windows PowerShell:

```powershell
$env:LLM_BACKEND='deepseek'
$env:LLM_BASE_URL='https://api.deepseek.com/anthropic'
$env:LLM_MODEL='deepseek-flash'
$env:LLM_API_KEY='<токен аккаунта Harness>'
$env:LLM_TIMEOUT_SECONDS='300'
$env:LLM_MAX_TOKENS='6000'
$env:LLM_USER_ID='sciaudit-project'
```

## 4. Финальный baseline (12 claims, полный текст статьи)

```bash
python run.py --method baseline \
  --input data/submission/inputs.jsonl \
  --output outputs/llm_raw.jsonl \
  --backend deepseek \
  --max-workers 4 \
  --tag postblind_baseline
```

Ожидаемо: `logs/baseline_postblind_baseline_<UTC>.jsonl` и `.manifest.json`;
12 успешных ответов + возможный один format-repair; ~20 секунд.

## 5. Финальный агент (retrieval → verification → self-check)

```bash
python run.py --method agent \
  --input data/submission/inputs.jsonl \
  --output outputs/agent_raw.jsonl \
  --top-k 12 \
  --max-workers 3 \
  --backend deepseek \
  --tag postblind_agent
```

Ожидаемо: 24 вызова, `logs/agent_postblind_agent_<UTC>.jsonl` и `.manifest.json`;
~36 секунд.

## 6. Ablation: простой retrieval без табличной стадии

```bash
export LLM_MAX_TOKENS=12000   # для этого прогона использовался увеличенный лимит
python run.py --method agent \
  --input data/submission/inputs.jsonl \
  --output outputs/agent_ablation_simple_postblind.jsonl \
  --retrieval simple \
  --top-k 12 \
  --max-workers 2 \
  --backend deepseek \
  --tag postblind_ablation_simple
```

Ожидаемо: `logs/agent_postblind_ablation_simple_<UTC>.jsonl` и `.manifest.json`.

## 7. Устойчивость: 12 claims × 2 преобразования × 3 повтора

Сначала (при необходимости) пересобрать варианты:

```bash
python scripts/build_robustness.py
```

Затем три прогона агента по вариантам:

```bash
python run.py --method agent \
  --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions.jsonl \
  --top-k 12 --max-workers 4 --backend deepseek --tag robustness_run1b

python run.py --method agent \
  --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions_repeat2.jsonl \
  --top-k 12 --max-workers 4 --backend deepseek --tag robustness_run2

python run.py --method agent \
  --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions_repeat3.jsonl \
  --top-k 12 --max-workers 4 --backend deepseek --tag robustness_run3
```

## 8. Анализ и отчёты

```bash
python scripts/analyze_results.py       # reports/metrics.json
python scripts/analyze_ablation.py      # reports/ablation.json
python scripts/analyze_robustness.py    # reports/robustness.json
```

`analyze_ablation.py` сам берёт новейший основной прогон агента
(`logs/agent_*_agent_*.jsonl`) и при отсутствии `outputs/agent_ablation_simple_postblind.jsonl`
подхватывает ablation-ответы из audit-лога.

## 9. Полная проверка после изменений

```bash
python -m pytest -q
python scripts/check_submission.py --data-dir data/submission
git status --short
```

## 10. Где лежат артефакты

| Артефакт | Путь |
|---|---|
| Входы (12 claims) | `data/submission/inputs.jsonl` |
| Ручная разметка | `data/submission/manual.jsonl` |
| Raw/corrected baseline | `data/submission/llm_raw.jsonl`, `llm_corrected.jsonl` |
| Raw/corrected агента | `data/submission/agent_raw.jsonl`, `agent_corrected.jsonl` |
| Review (автоматический Codex) | `data/submission/reviews.jsonl` |
| Итоговая разметка | `data/submission/final_annotations.jsonl` |
| Полные тексты статей | `data/papers/*.json`, `data/papers/source/*.pdf` |
| Устойчивость | `data/robustness/` |
| Финальные логи | `logs/*_postblind_*` |
| Метрики/отчёты | `reports/metrics.json`, `ablation.json`, `robustness.json`, `report.md` |
| Защита | `reports/defense_slides.pptx`, `reports/defense.md` |

## 11. Важные оговорки

- `temperature=0` не гарантирует побитовую воспроизводимость: повторные прогоны
  могут менять rationale/наборы corroborating-блоков. Логи фиксируют конкретный
  прогон.
- `source_location` никогда не передаётся в модель; это human-only метаданные.
- `reviews.jsonl` — автоматический review Codex (LLM); пометка в `reviewer_id`.
  Детали — в `docs/AI_CROSS_CHECK.md`.
- Все команды выше не содержат секретов. `LLM_API_KEY` передаётся только через
  переменную окружения.
