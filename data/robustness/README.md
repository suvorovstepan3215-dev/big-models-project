# Проверка устойчивости агента

Здесь лежит отдельный эксперимент из §6 отчёта: агент запускается на тех же
settings (модель, промпты, `temperature=0`, `top-k=12`) на смыслосохраняющих
изменениях входа. Варианты **не добавляются** в итоговую разметку.

## Файлы

| Файл | Назначение |
|---|---|
| `claim_paraphrases.jsonl` | Перефразы 12 claims, независимо подтверждённые вторым участником (поле `checked_by`). |
| `inputs.jsonl` | 24 входа агента: `*_paraphrase` (исходная статья) и `*_format` (изменённая статья). |
| `manifest.jsonl` | Соответствие «исходный claim → вариант», тип преобразования, подтверждение эквивалентности. |
| `papers/<paper_id>_format.json` | Копии полных статей с нейтральным изменением форматирования (переносы строк, разделители таблиц). Числа, условия и `bid` не изменены. |
| `predictions.jsonl` | Канонические ответы агента на 24 варианта (повтор 1). |
| `predictions_repeat2.jsonl`, `predictions_repeat3.jsonl` | Повторы 2 и 3 для оценки стабильности; используются только анализом. |

## Как получено

```bash
python scripts/build_robustness.py
python run.py --method agent --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions.jsonl --top-k 12 --max-workers 4 --tag robustness_run1
python scripts/analyze_robustness.py
```

`scripts/build_robustness.py` перекладывает текст абзацев на другую ширину строки
и превращает фрагменты таблиц в строки с явными разделителями, после чего
**проверяет равенство последовательностей токенов** каждого блока оригиналу.
Логи прогонов и манифесты — в `logs/`, метрики — в `reports/robustness.json`.
