# Вклад участников

> **Перед сдачей:** проверьте, что приведённые действия и время соответствуют
> реальной работе. Ручная разметка, review и corrected-файлы подготовлены в
> интерактивной сессии со студентом и под его инструкцией (см. `docs/PROVENANCE.md`).

## Состав команды

| Роль | Имя | Статья из пула | Claims |
|---|---|---|---|
| Goodbye_Team (единственный участник) | **Суворов Степан Александрович, MFAI-03** | № 3 CTBench (ICML 2025, PMLR 267) **и** № 4 OODRobustBench (ICML 2024, PMLR 235) — обе статьи | 12 (`ctbench_c01…c06`, `oodrobust_c01…c06`) |

*Примечание:* **Goodbye_Team** выполнила проект в solo-формате: один участник на обе
статьи. `reviews.jsonl` заполнен автоматическим review Codex (LLM) и явно помечен как
AI; подробности — `docs/AI_CROSS_CHECK.md`, `docs/PROVENANCE.md`.

## Суворов Степан Александрович — статья № 3, CTBench

**Данные и разметка**
- выбрал статью № 3 и 6 утверждений (`data/submission/inputs.jsonl`), указал точные
  места: Table 1 (p. 5), §4.2 (p. 5), Table 2/§5.2 (p. 6), App. B.7/Table 5 (p. 17);
- проверил полный текст `data/papers/CTBENCH_2025.json` (669 блоков) и извлечение
  таблиц против PDF; зафиксировал ограничения фрагментации таблиц;
- выполнил ручную разметку 6 claims (`manual.jsonl`, `annotator_id=suvorov_stepan`) —
  verdict, evidence, обоснование; для c03 принял строгий `overclaimed`
  (числа статьи относятся к примеру TAPS против IBP, а claim говорит о
  «recent methods»);
- заполнил проверку ответов baseline и агента по этим claims
  (`llm_corrected.jsonl`, `agent_corrected.jsonl`), включая вердиктную правку c03;
- заполнил `final_annotations.jsonl` по своей разметке.

**Код**
- `scripts/prepare_papers.py` — воспроизводимое извлечение полного текста и `bid`;
- `src/paper_loader.py` — загрузка/валидация полного текста статьи;
- `src/retrieval.py` — BM25-ретривер, восстановление областей таблиц,
  детерминированная сортировка (`find_table_regions`, `retrieve_evidence`);
- `tests/test_retrieval.py` — тесты токенизации, BM25, областей таблиц и ablation-режима;
- проверка того, что ключевые таблицы и числа CTBench (Table 1, 2, 5) корректно
  представлены в блоках (`b00065…b00086`, `b00092…b00096`, `b00425…b00429`).

**Эксперименты и анализ**
- прогоны baseline/агента на CTBench, разбор retrieval-статистики;
- ablation «простой BM25 top-12» и разбор ошибок c01/c02/c05/c06;
- разбор общей ошибки обеих моделей на c03 (`warranted` вместо `overclaimed`);
- проверка hold-out-статьи OODRobustBench (по заявленному протоколу — без настройки по ней);
- разделы отчёта: данные/извлечение, retrieval, ошибки, ablation.

## Суворов Степан Александрович — статья № 4, OODRobustBench

**Данные и разметка**
- выбрал статью № 4 и 6 утверждений; места: Abstract/Intro (p. 1–2), §4.3 (p. 6),
  §5 (p. 7);
- проверил полный текст `data/papers/OODROBUSTBENCH_2024.json` (573 блока) и
  извлечение против PDF;
- выполнил ручную разметку 6 claims (`manual.jsonl`, `annotator_id=suvorov_stepan`); для ood c03 зафиксировал сверку
  сводных 18/31/24% с разбивкой §3.2 (18/20/27 и 18/42/22);
- заполнил проверку ответов baseline и агента по этим claims (`llm_corrected.jsonl`,
  `agent_corrected.jsonl`);
- заполнил `final_annotations.jsonl` по своей разметке.

**Код**
- `src/llm_client.py` — адаптеры модели: OpenAI-compatible и DeepSeek Messages API
  Harness-аккаунта, retry/backoff, валидация JSON, запрет утечки секретов в логи;
- `src/agent.py` — стадии verification и self-check, audit-лог стадий;
- `run.py` — единый интерфейс запуска baseline/агента, конкурентность, run manifest
  (модель, параметры, SHA-256 входа/выхода, usage, `prompt_sha256`);
- `tests/test_llm_and_schema.py`, `tests/test_prompt_context.py` — тесты JSON-контракта,
  retry формата и исключения `source_location` из запросов;
- `scripts/analyze_results.py`, `scripts/analyze_ablation.py`,
  `scripts/analyze_robustness.py`.

**Эксперименты и анализ**
- настройка вызовов DeepSeek 4.1 Flash через DeepSeek Harness, проверка
  воспроизводимости и логирования;
- прогоны baseline/агента на OODRobustBench; проверка ответов модели;
- дизайн и прогоны проверки устойчивости (перефраз + формат, 3 повтора);
- разделы отчёта: три метода, устройство агента, результаты, устойчивость, ограничения.

## Общая часть (Goodbye_Team)

- `data/submission/inputs.jsonl`, `paper_sources.jsonl` — статьи, claims, метаданные;
- протокол эксперимента и заморозка промптов до первого прогона;
- `data/submission/final_annotations.jsonl` — итоговая разметка 12 claims;
- ablation, анализ ошибок и ограничений, отчёт `reports/report.md`;
- проверки: `python -m pytest -q`, `scripts/validate.py`, `scripts/check_submission.py`.

## Фактическое время (из файлов разметки)

| Блок работы | Статья № 3 (CTBench) | Статья № 4 (OODRobustBench) | Всего |
|---|---:|---:|---:|
| Ручная разметка (`manual.jsonl`) | 51 мин | 61 мин | **112 мин** |
| Проверка ответов baseline (`llm_corrected.jsonl`) | 31 мин | 28 мин | **59 мин** |
| Проверка ответов агента (`agent_corrected.jsonl`) | 21 мин | 13 мин | **34 мин** |

Проверка baseline: 6 записей с правками (вердикт c03 и evidence). Проверка агента:
6 записей (вердикт c03 и evidence). `reviews.jsonl` содержит автоматический
Codex-review (LLM); время review не фиксировалось.

Примечание: это фактические значения, зафиксированные в `human_minutes` (не
инструментальные таймстемпы). Время ручной разметки называл сам студент в
интерактивной сессии; значения corrected-файлов внесены по указанию студента и
подтверждены как фактические.
