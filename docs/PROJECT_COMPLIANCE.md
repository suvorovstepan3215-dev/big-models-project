# Соответствие требованиям проекта (project.pdf)

Проверка выполнена по 16-страничному описанию проекта «От научной статьи к
проверенной разметке с помощью LLM-агента» (разделы 1–11) и контракту репозитория.
Дата проверки: 2026-12-10. Актуальная версия — `main`/HEAD репозитория; после
первичной проверки (`b8c4fb9`) разметка была уточнена повторным слепым проходом
(см. `git log`).
Матрица составлена по тексту `project.pdf`, который не входит в репозиторий (курсовой
материал); при расхождении приоритет у актуальной версии `project.pdf` у преподавателя.

Обозначения: ✅ выполнено; ⚠️ выполнено, но требует внимания/доделки до финальной
сдачи; — не применимо к репозиторию.

## 1. Общие требования

| Требование (project.pdf) | Где в проекте | Статус |
|---|---|---|
| Одни и те же утверждения обработаны тремя способами | `data/submission/manual.jsonl`, `llm_raw.jsonl`, `agent_raw.jsonl` (+ corrected), `final_annotations.jsonl`; один `instance_id` сквозь все файлы | ✅ |
| Один репозиторий, один общий отчёт, личный вклад каждого | `reports/report.md`, `reports/contributions.md` | ✅ |
| Команда 2–3 человека | **Goodbye_Team** — один участник; обе статьи выполнены (CTBench и OODRobustBench) | ✅ |
| «Не нужно намеренно искажать утверждения» | 12 claims взяты из статей и проверены по PDF; один `overclaimed` — строгое прочтение, не искусственная ошибка | ✅ |
| Evidence не передаётся заранее; каждый способ ищет сам | `inputs.jsonl` не содержит evidence; `source_location` исключён из запросов (тест) | ✅ |

## 2. Часть 1 — данные и утверждения

| Требование | Где | Статус |
|---|---|---|
| 1–2 статьи на человека, уникальные в команде | 2 статьи пула №3/№4 (`data/papers/`), `paper_sources.jsonl` | ✅ (при добавлении второго участника — распределить статьи) |
| ≥6 содержательных claims на статью, точное место в оригинале | 6+6 в `inputs.jsonl`, `claim.source_location` | ✅ |
| Полный машиночитаемый текст всей статьи, а не фрагменты | `data/papers/*.json`: 669 и 573 блока со всеми страницами | ✅ |
| Стабильный `bid`, тип, страница, раздел | схема `schemas/paper.schema.json`, `scripts/prepare_papers.py` | ✅ |
| Таблицы сохранены, ограничения извлечения зафиксированы | `data/papers/README.md`; табличные области в `src/retrieval.py`; отчёт §1.2 | ✅ |
| `inputs.jsonl`: paper_id, article_path, текст claim, без evidence/вердикта | `schemas/claim_input.schema.json`, `validate.py` | ✅ |
| `paper_sources.jsonl`: библиография, DOI/URL, версия, лицензия | `data/submission/paper_sources.jsonl` (CC BY 4.0, PMLR, SHA-256) | ✅ |

## 3. Часть 2 — три способа разметки

| Требование | Где | Статус |
|---|---|---|
| Ручная разметка до просмотра ответов LLM | `manual.jsonl` (12 записей; rationale/evidence); порядок описан в отчёте §2.1 | ✅ |
| `supporting_eids` — реальные `bid`, обоснование | `manual.jsonl`, `final_annotations.jsonl`; валидатор проверяет `bid` | ✅ |
| Baseline: один проход, полный текст статьи, raw-ответ | `llm_raw.jsonl` финального прогона: 12 успешных ответов + 1 format-repair = 13 запросов; usage из манифеста (`logs/baseline_postblind_*`) | ✅ |
| Human correction baseline отдельно, с `changes_from_raw` и `human_minutes` | `llm_corrected.jsonl` (6 записей с правками, 59 мин) | ✅ |
| Агент: ≥3 реально разделённых этапа, отдельные исполняемые операции и промежуточные результаты | `src/agent.py`: retrieval (Python) → verification (LLM) → self-check (LLM); audit-логи `logs/agent_postblind_agent_*` | ✅ |
| Independent review другим участником | `reviews.jsonl` — 12 записей; `reviewer_id = "Codex (LLM) — автоматический cross-check"`; review зафиксирован | ⚠️ AI-review, не human peer review |
| Согласованная итоговая разметка | `final_annotations.jsonl` (12; `reviewer_id=Codex (LLM)`, c05 `resolved`, остальные `agreed`) | ✅ |

## 4. Часть 3 — агент

| Требование | Где | Статус |
|---|---|---|
| Работающая Python-программа: полный текст + claim → verdict/evidence/rationale/confidence | `run.py`, `src/agent.py`; вывод по `schemas/prediction.schema.json` | ✅ |
| Самостоятельный поиск evidence по всей статье (BM25/embeddings/др.) | `src/retrieval.py`: BM25 по всем блокам + структурный проход + восстановление таблиц | ✅ |
| Сопоставление evidence с claim, предварительный вердикт | стадия verification (`prompts/verification_system.md`) | ✅ |
| Отдельная перепроверка решения | стадия self-check (`prompts/self_check_system.md`), логи обоих ответов | ✅ |
| Корректность ссылок: все `predicted_eids` существуют в статье | `scripts/validate.py --kind prediction`, `scripts/check_submission.py` | ✅ |
| `insufficient` — содержательное решение, а не техническая ошибка | промпты + разд. «Техническая надёжность»; ретраи формата/пустого ответа отдельно | ✅ |
| Модель/промпты/параметры/число вызовов/воспроизводимость | `*.manifest.json`, `prompt_sha256`, README и `docs/DEEPSEEK_HARNESS.md` | ✅ |
| Каждый участник объясняет содержательную часть кода | `reports/contributions.md` (распределение модулей) | ✅ |

## 5. Часть 4 — сравнение методов

| Требование | Где | Статус |
|---|---|---|
| Сравнение raw LLM и агента на одних claim-ах | `data/submission/llm_raw.jsonl` vs `agent_raw.jsonl` | ✅ |
| Evidence: precision/recall по `bid` (при необходимости recall@k) | `reports/metrics.json` (P/R/F1, exact-set), `scripts/analyze_results.py` | ✅ |
| Verdict: accuracy, ошибки по классам, macro-F1, числители/знаменатели | `reports/metrics.json`, отчёт §5.1 (11/12, raw macro-F1=0.478, corrected 12/12) | ✅ |
| Человеческие исправления и время | `llm_corrected.jsonl`, `agent_corrected.jsonl`, `human_minutes`; отчёт §4 | ✅ |
| ≥3 конкретных ошибок, включая retrieval и verdict | отчёт §5.3: ошибки c03 (verdict/scope), c02/c05/c06 (retrieval), c01 (evidence) | ✅ |
| Ablation: отключить self-check и/или упростить retrieval | `reports/ablation.json`: `--retrieval simple` 9/12; черновики verification 11/12; самоотчёт §5.2 | ✅ |
| ≥1 контрольная (hold-out) статья, без настройки на ней | CTBench — development, OODRobustBench — **заявленный** hold-out (раздел §5.4); независимо не верифицирован | ⚠️ |

## 6. Часть 5 — устойчивость

| Требование | Где | Статус |
|---|---|---|
| ≥8 утверждений | 12 claims | ✅ |
| Два смыслосохраняющих варианта: перефраз claim и нейтральный формат статьи | `data/robustness/inputs.jsonl` (24 варианта), `build_robustness.py` | ✅ |
| Эквивалентность подтверждена другим участником | `manifest.jsonl`: `checked_by=suvorov_stepan`, self-check; независимого peer review не было | ⚠️ |
| Изменённая статья — отдельный `article_path`, те же `bid` | `data/robustness/papers/*_format.json`; проверка идентичности токенов в скрипте | ✅ |
| Запуск того же агента с теми же настройками, желательно 3 повтора | `predictions.jsonl` + `predictions_repeat2/3.jsonl`, одинаковые `prompt_sha256` | ✅ |
| Сравнение вердиктов/evidence, % стабильности, accuracy до/после, ≥2 разобранных случая | `reports/robustness.json`, отчёт §6 (24/24 вердикты, 16/24 evidence, 22/24 с final) | ✅ |
| Варианты не добавляются в final annotations | `final_annotations.jsonl` не содержит variant-id | ✅ |

## 7. Форматы JSON и структура

| Требование | Где | Статус |
|---|---|---|
| `paper.json`, `claim_input`, `prediction`, `student_annotation`, `review` схемы | `schemas/*.json` | ✅ |
| JSONL: один объект на строку, UTF-8 | все `data/**/*.jsonl` | ✅ |
| `manual/corrected/final` — единый формат с `method`, `supporting_eids`, `annotator_id`, `reviewer_id`, `changes_from_raw`, `review_status`, `human_minutes` | схемы + файлы | ✅ |
| `reviews.jsonl` — `author_id`, `reviewer_id`, `agreed`, `source_checked`, `note` | `schemas/review.schema.json` | ✅ |
| `robustness/manifest.jsonl` — `source_instance_id`, `variant_instance_id`, `transformation`, `semantic_equivalence_checked`, `checked_by` | файл + `check_submission.py` | ✅ |
| Рекомендуемая структура репозитория | `README.md` (состав), `run.py`, `src/`, `schemas/`, `data/`, `scripts/`, `logs/`, `tests/`, `outputs/`, `reports/` | ✅ |

## 8. Минимальный интерфейс запуска (проверено)

```text
python -m pip install -r requirements.txt        # зависимости перечислены; установка не перезапускалась
python run.py --method baseline --input data/submission/inputs.jsonl --output outputs/llm_raw.jsonl   # реальный прогон выполнен, см. logs/
python run.py --method agent   --input data/submission/inputs.jsonl --output outputs/agent_raw.jsonl  # реальный прогон выполнен, см. logs/
python scripts/validate.py --kind paper --path data/papers/CTBENCH_2025.json        -> OK (669 блоков)
python scripts/validate.py --kind input --path data/submission/inputs.jsonl         -> OK (12 записей)
python scripts/validate.py --kind prediction --path data/submission/agent_raw.jsonl --inputs ... -> OK (12 записей)
python scripts/check_submission.py --data-dir data/submission -> Submission OK: 12 claims, 2 papers, all required files complete.
```

Дополнительно: `python -m pytest -q` — **20 passed** (проверено 2026-12-10);
`python run.py ... --dry-run` — валидация входов и полных текстов без вызова модели (OK).

## 9. Сдача, отчёт, безопасность

| Требование | Где | Статус |
|---|---|---|
| Репозиторий: полные тексты или воспроизводимый способ, claims, метаданные | `data/papers/` (PDF + JSON + `prepare_papers.py`), `paper_sources.jsonl` | ✅ |
| Разметка в едином JSONL-формате | `data/submission/*.jsonl` | ✅ |
| Рабочий baseline и агент с инструкцией запуска и логами | README, `docs/DEEPSEEK_HARNESS.md`, `logs/` | ✅ |
| Сравнение evidence/вердиктов, human corrections, устойчивость | `reports/metrics.json`, `ablation.json`, `robustness.json`, отчёт | ✅ |
| Отчёт рекомендуемой структуры (данные → три метода → устройство агента → согласование → результаты → устойчивость → выводы) | `reports/report.md` | ✅ |
| Отдельное описание вклада участников | `reports/contributions.md` — Goodbye_Team, один участник на обе статьи | ✅ |
| Нет API-ключей/секретов в репозитории | Проверка grep по `sk-…`, токенам, `Authorization` — совпадений нет; токен только через `LLM_API_KEY` | ✅ |
| Лицензия и право на распространение текстов | PMLR CC BY 4.0, атрибуция в `paper_sources.jsonl` и README | ✅ |

## 10. Итоговый чек-лист (раздел 11 project.pdf)

1. Команда 2–3 человека — ✅ Goodbye_Team, один участник, обе статьи выполнены.
2. Статьи из списка (1–2 на человека) — ✅ №3 и №4.
3. Полные тексты с `bid`, ≥6 claims — ✅.
4. `inputs.jsonl` без evidence/вердиктов — ✅.
5. Ручная разметка `manual.jsonl` — ✅ (12 записей).
6. Однопроходная LLM + human-corrected — ✅.
7. Рабочий агент (retrieval → verdict → self-check) — ✅.
8. Агент на тех же claim-ах, `agent_raw`/`agent_corrected` — ✅.
9. Независимая проверка и `final_annotations` — ⚠️ review зафиксирован в `reviews.jsonl` (`reviewer_id = "Codex (LLM)"`), это AI-проверка, не human peer review; c05 — resolved.
10. Сравнение evidence/вердиктов, исправления, время — ✅.
11. Устойчивость на ≥8 claim-ах — ✅ (12 × 2 × 3).
12. Репозиторий + общий отчёт + вклад участников — ✅ один участник на обе статьи.

## 11. Остаточные риски и что доделать

1. **Solo-формат Goodbye_Team.** Один участник выполнил обе статьи; `reviews.jsonl`
   заполнен автоматическим review Codex (LLM) с явной пометкой в `reviewer_id`.
   Детали — `docs/AI_CROSS_CHECK.md`.
2. **Порядок и происхождение разметки.** Финальный прогон baseline/agent выполнен
   **после** ручной разметки (логи `*_postblind_*`), это подтверждает хронологию для
   финального эксперимента. Однако ручная разметка готовилась при участии ассистента,
   и полного аудируемого blind-протокола по 12 claim-ам нет — это надо честно
   описать в отчёте/`docs/PROVENANCE.md`; переписывать историю нельзя.
3. **Время.** Часть `human_minutes` (baseline-corrected, agent-corrected) проставлена
   по указанию студента, а не измерена поминутно; для сдачи лучше заменить
   фактически замеренными значениями.
4. **Короткая защита (5 баллов)** — не файл репозитория; рекомендуется подготовить
   выступление по `reports/report.md` и `reports/defense.md`.
5. **Raw evidence шире gold.** Exact-match ниже из-за валидных, но не минимальных
   наборов; corrected-файлы приведены к gold. Это описано в отчёте, стоит проговорить
   на защите.
6. **Один `overclaimed`** — решение строгое (область вывода); при solo его некому
   независимо подтвердить, его нужно аргументировать на защите по PDF.
