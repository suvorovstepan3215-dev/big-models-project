# SciAudit — evidence-grounded проверка научных утверждений

Проект сравнивает три способа проверки научных claims: ручную разметку, однопроходный LLM-baseline и многошаговый агент. Целевая модель — **DeepSeek 4.1 Flash**: в установленном DeepSeek Harness это стандартная модель агента `deepseek-flash` (`DeepSeek-V4.1-Flash`), вызываемая через DeepSeek Messages API аккаунт-провайдера Harness. Секреты в репозиторий не добавляются; конфигурация — через переменные окружения (`.env.example`, `docs/DEEPSEEK_HARNESS.md`).

**Статус:** финальный прогон baseline и агента выполнен **после** итоговой ручной разметки; сырые ответы, логи, corrected-файлы и метрики пересобраны. Ручная разметка — 12 claims, 112 минут (фактическое время, зафиксированное в `human_minutes`); ablation retrieval/self-check и проверка устойчивости (12 claims × 2 преобразования × 3 повтора) сохранены. Итоговый отчёт — `reports/report.md`, метрики — `reports/metrics.json`, `reports/ablation.json`, `reports/robustness.json`. Провенанс — `docs/PROVENANCE.md`.

**Команда:** **Goodbye_Team** — Суворов Степан Александрович, MFAI-03 (один участник), обе статьи (№3 CTBench, №4 OODRobustBench), 12 claims. `reviews.jsonl` заполнен автоматическим review Codex (LLM) с пометкой в `reviewer_id`; детали — `docs/AI_CROSS_CHECK.md`, провенанс — `docs/PROVENANCE.md`. Соответствие требованиям проекта — `docs/PROJECT_COMPLIANCE.md`.

## Выбранные статьи из курсового списка

Обе статьи сверены с [открытой таблицей разрешённого пула](https://docs.google.com/spreadsheets/d/1wZ6Q3-pDKXVAfmEyQ-QRANzLvHAuafJGuNlCPaq-bO4/edit?usp=sharing). Их номера в столбце `ID` — **3** и **4** (приоритет P1):

1. **№ 3 — CTBench: A Library and Benchmark for Certified Training**, Yuhao Mao, Stefan Balauca, Martin Vechev, ICML 2025, PMLR 267. [Страница публикации](https://proceedings.mlr.press/v267/mao25a.html).
2. **№ 4 — OODRobustBench: a Benchmark and Large-Scale Analysis of Adversarial Robustness under Distribution Shift**, Lin Li, Yifei Wang, Chawin Sitawarin, Michael W. Spratling, ICML 2024, PMLR 235. [Страница публикации](https://proceedings.mlr.press/v235/li24bp.html).

Исходные PDF включены в Git: `data/papers/source/CTBENCH_2025.pdf` и `data/papers/source/OODROBUSTBENCH_2024.pdf`. Полные текстовые представления извлечены из всех страниц (669 и 573 блока) в `data/papers/CTBENCH_2025.json` и `data/papers/OODROBUSTBENCH_2024.json`. Для каждой статьи подготовлено по шесть claims в `data/submission/inputs.jsonl`. Таблица, версия PDF, SHA-256 и лицензия указаны в `data/submission/paper_sources.jsonl`.

PDF опубликованы PMLR по лицензии **CC BY 4.0**. При повторном использовании сохраняйте атрибуцию и ссылку на исходную публикацию; условия и ссылка на лицензионное соглашение записаны в метаданных.

Входы содержат только claims и служебную локацию для ручной проверки; они **не содержат** `evidence_pack`, заранее выбранных evidence IDs, gold-вердиктов или ручной разметки. `source_location` остаётся подсказкой только для людей и технически исключён из запросов к модели (см. `tests/test_prompt_context.py`). Baseline получает полный текст статьи и claim, а агент самостоятельно ищет evidence по всем блокам (BM25 + восстановление таблиц), затем отдельно выполняет verification и self-check.

## Результаты (кратко)

| Метод | Верных вердиктов | Evidence precision | Evidence recall |
|---|---:|---:|---:|
| LLM baseline (raw) | 11/12 | 0.962 | 0.806 |
| LLM baseline (после проверки человеком) | 12/12 | 1.000 | 1.000 |
| Агент (raw) | 11/12 | 0.931 | 0.871 |
| Агент (после проверки человеком) | 12/12 | 1.000 | 1.000 |
| Агент без табличного retrieval (ablation) | 9/12 | 0.636 | 0.452 |

Итоговая разметка: **11 `warranted` + 1 `overclaimed`** (`ctbench_c03`: в статье
8.15%/2.48% посчитаны для примера TAPS против IBP, а claim обобщает на «recent methods»).
Обе модели пропустили именно этот `overclaimed` (11/12); после человеческой проверки
вердикты исправлены. **Corrected-строки — это не качество модели:** они получены после
правок человека, приведённых к той же gold-разметке. Raw-ответы цитируют более широкие
валидные наборы evidence (exact-set 6/12), corrected-файлы приведены к минимальному
gold — точное совпадение `bid` неполно, см. §5.1 отчёта. Все оценки — на 12 claims
из двух статей; 112/59/34 минуты — фактические значения из `human_minutes` (не
инструментальные таймстемпы).

## Состав репозитория

```text
README.md
RUNBOOK.md                 # полный набор команд для воспроизведения
AGENTS.md
requirements.txt
pyproject.toml
.env.example
run.py                     # запуск baseline / агента / ablation
src/                       # загрузчик, BM25+табличный retrieval, LLM-клиенты, агент, валидаторы
schemas/                   # JSON Schema
prompts/                   # системные промпты (заморожены, хэши в отчёте)
scripts/                   # подготовка статей, робастность, валидация, scoring, анализ
tests/
data/
  papers/                  # оригинальные PDF и полный текст
  examples/                # синтетические примеры из шаблона, не результаты
  submission/              # claims, источники, разметки, ответы, review, итог
  robustness/              # варианты входа, изменённые статьи, предсказания
docs/                      # план, руководство по разметке, Harness, provenance
logs/                      # audit-логи и run manifests эксперимента (включены в Git)
outputs/                   # ответы запусков (генерируются заново, не коммитятся)
reports/                   # отчёт, вклад, метрики
```

Схемы и синтетические примеры взяты из шаблона курса [`mcpushka/project-repo`](https://github.com/mcpushka/project-repo); файлы из `data/examples/` нельзя включать в научные результаты. Старый `LIBERO_Plus_track_a_inputs (1).jsonl` сохранён как legacy-материал и не является входом нового процесса: он содержит заранее подготовленные `evidence_pack`/`allowed_evidence_ids`.

## Установка и подготовка данных

```bash
python -m venv .venv
source .venv/bin/activate             # Windows: .\\.venv\\Scripts\\activate
python -m pip install -r requirements.txt
python scripts/validate.py --kind paper --path data/papers/CTBENCH_2025.json
python scripts/validate.py --kind paper --path data/papers/OODROBUSTBENCH_2024.json
python scripts/validate.py --kind input --path data/submission/inputs.jsonl
```

Повторная генерация JSON извлечения с проверкой SHA-256:

```bash
python scripts/prepare_papers.py
```

Скрипт использует оригинальные PDF из `data/papers/source/`; если локальной копии нет, он может получить закреплённый Git blob через GitHub API. `pymupdf` нужен только для повторного извлечения текста; остальной пайплайн работает без него.

## Запуск модели в DeepSeek Harness

Настройка окружения — по `.env.example` и `docs/DEEPSEEK_HARNESS.md`. Два адаптера: `LLM_BACKEND=deepseek` (DeepSeek Messages API Harness-аккаунта, использован в эксперименте) или `LLM_BACKEND=openai` (любой OpenAI-compatible endpoint). Токен передаётся только через `LLM_API_KEY`. Полный воспроизводимый набор команд — в **[RUNBOOK.md](RUNBOOK.md)**.

```bash
python run.py --method baseline --input data/submission/inputs.jsonl \
  --output outputs/llm_raw.jsonl --tag postblind_baseline

python run.py --method agent --input data/submission/inputs.jsonl \
  --output outputs/agent_raw.jsonl --top-k 12 --max-workers 3 --tag postblind_agent

# ablation: BM25 top-12 без табличной стадии
python run.py --method agent --input data/submission/inputs.jsonl \
  --output outputs/agent_ablation_simple_postblind.jsonl --retrieval simple --tag postblind_ablation_simple
```

`baseline` — один LLM-вызов с полным текстом статьи и claim. `agent` — отдельные исполняемые стадии retrieval → verification → self-check; каждый шаг и все кандидаты сохраняются в `logs/`, параметры и SHA-256 входа/выхода — в `*.manifest.json`. В модельный запрос не передаются `source_location`, ручные аннотации или готовые evidence. Технический отказ модели не подменяется вердиктом `insufficient`; для сбоев формата/пустого ответа есть ограниченные технические ретраи, которые видны в логах.

## Проверка устойчивости

```bash
python scripts/build_robustness.py   # 12 claims x (парафраз + нейтральный формат)
python run.py --method agent --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions.jsonl --top-k 12 --max-workers 4 --tag robustness_run1
# повторы 2 и 3 — в predictions_repeat2.jsonl / predictions_repeat3.jsonl
python scripts/analyze_robustness.py
```

Изменённые статьи хранятся отдельно в `data/robustness/papers/`; скрипт проверяет, что последовательности токенов блоков не изменились (меняется только форматирование), поэтому числа, условия и `bid` сохраняются. Перефразы проверены внутри проекта; в манифесте `checked_by = suvorov_stepan` с пометкой self-check — это не независимый peer review.

## Ручная разметка и честное сравнение

- До вызова модели выполняется ручная разметка claims (`manual.jsonl`); провенанс и помощь при подготовке описаны в `docs/PROVENANCE.md`.
- Затем запускается baseline; исходные ответы сохраняются в `llm_raw.jsonl`, человеческие исправления — отдельно в `llm_corrected.jsonl`.
- Агент запускается на тех же входах без доступа к ручным ответам и готовым evidence. Его raw и corrected результаты также хранятся отдельно.
- Другой участник проверяет каждый claim по оригинальному PDF. Разногласия разрешаются по первоисточнику; только согласованные записи идут в `final_annotations.jsonl`.
- Везде используется один `instance_id`. `predicted_eids` — историческое имя поля из шаблона; значения в нём являются `bid` блоков соответствующей статьи.
- Допустимые вердикты: `warranted`, `overclaimed`, `contradicted`, `insufficient`. Последний означает содержательную недостаточность evidence после поиска, а не техническую ошибку модели.

## Проверки и отчёт

```bash
python -m pytest -q
python scripts/validate.py --kind prediction --path data/submission/agent_raw.jsonl \
  --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/manual.jsonl \
  --inputs data/submission/inputs.jsonl
python scripts/check_submission.py --data-dir data/submission
python scripts/score.py --gold data/submission/final_annotations.jsonl \
  --pred data/submission/agent_raw.jsonl
python scripts/analyze_results.py       # сырые/corrected vs итог
python scripts/analyze_ablation.py      # retrieval + self-check ablation
python scripts/analyze_robustness.py    # устойчивость; повторы подхватываются из
                                        # data/robustness/predictions_repeat*.jsonl
```

План работы и руководство по ручной разметке: `docs/EXPERIMENT_PLAN.md` и `docs/ANNOTATION_GUIDE.md`. Настройка целевой модели и точные команды: `docs/DEEPSEEK_HARNESS.md`. Провенанс материалов: `docs/PROVENANCE.md`; автоматический кросс-чек: `docs/AI_CROSS_CHECK.md`. Итоговый отчёт, защита и вклад участников — в `reports/` (`report.md`, `defense.md`, `defense_slides.pptx`, `contributions.md`).
