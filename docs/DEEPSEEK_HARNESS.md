# Вызов модели через DeepSeek Harness

## Целевая модель

Целевая модель проекта — **DeepSeek 4.1 Flash**. В установленном DeepSeek Harness её
несёт стандартная модель агента `deepseek-flash` (в метаданных адаптера Harness:
`DeepSeek-V4.1-Flash`, контекст 1M токенов). Эксперимент выполнен именно на ней;
точный id, endpoint и параметры записаны в `logs/*.manifest.json` и в каждом
audit-логе. Модель может быть заменена через переменные окружения без изменения
кода и форматов файлов.

## Два адаптера в `src/llm_client.py`

1. **`deepseek`** — DeepSeek Messages API, используемый аккаунт-провайдером Harness:
   `https://api.deepseek.com/anthropic/v1/messages`, заголовок авторизации
   аккаунт-сессии `x-dsh-auth-token`, `anthropic-version: 2023-06-01`.
   Именно этот адаптер использован для записанного эксперимента.
2. **`openai`** — переносимый OpenAI-compatible chat-completions адаптер
   (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`) для Harness-развёртываний,
   отдающих такой endpoint.

Оба адаптера реализуют один интерфейс `complete_json(system, user)`, возвращают
текст ассистента и usage. Токен читается только из переменной окружения
`LLM_API_KEY`; он не записывается в репозиторий, промпты, логи и не печатается
в сообщениях об ошибках.

## Переменные окружения

```bash
# Адаптер DeepSeek Messages (записанный эксперимент)
export LLM_BACKEND=deepseek
export LLM_BASE_URL=https://api.deepseek.com/anthropic
export LLM_MODEL=deepseek-flash
export LLM_API_KEY=<токен аккаунта из вашего Harness; не коммитить>
export LLM_TIMEOUT_SECONDS=300
export LLM_MAX_TOKENS=6000
export LLM_USER_ID=sciaudit-project

# Альтернатива: OpenAI-compatible endpoint
# export LLM_BACKEND=openai
# export LLM_BASE_URL=https://<harness-host>/v1
# export LLM_MODEL=<id модели, например deepseek-v4-1-flash-1017>
# export LLM_API_KEY=<ключ>
```

`openai` остаётся значением по умолчанию, если `LLM_BACKEND` не задан: так проект
запускается на любом Harness с chat-completions endpoint. В записанном
эксперименте использовался `deepseek`.

## Параметры и воспроизводимость

- `temperature = 0`, `stream = false`, полный текст статьи передаётся baseline-ом
  одним запросом (для обеих статей контекст 1M позволяет это без усечения).
- Агент делает отдельные запросы на стадии verification и self-check; retrieval
  выполняется детерминированно на Python (BM25 + восстановление таблиц).
- Если ответ модели не проходит JSON-схему, разрешён один технический запрос на
  исправление формата (`complete_json_checked`), который сохраняется в audit-логе
  как `format_repair_attempts`. Это не второй проход поиска evidence.
  Каждый такой запрос — **дополнительный вызов модели**: фактическое число запросов
  в отчёте считается как «обычные ответы + format_repair_attempts». Usage ремонтных
  попыток в ранних версиях логов не сохранялся (в baseline-прогоне их две:
  `ctbench_c06` и `oodrobust_c06`); в текущей версии код записывает usage каждой
  попытки в audit-лог, начиная со следующего запуска.
- `prompt_sha256` в каждом run manifest фиксирует версию промптов
  (`prompts/*.md`); изменение промпта после начала эксперимента недопустимо.
- Каждый запуск пишет `logs/<method>_<tag>_<utc>.jsonl` (по записи на claim:
  кандидаты retrieval, raw verification, raw self-check, финальный ответ,
  usage, timing) и `logs/<method>_<tag>_<utc>.manifest.json` (команда,
  аргументы, SHA-256 входа и выхода, модель, суммарный usage).

## Точные команды эксперимента

```bash
# baseline: один запрос на claim, полный текст статьи
python run.py --method baseline --input data/submission/inputs.jsonl \
  --output outputs/llm_raw.jsonl --tag postblind_baseline

# агент: retrieval -> verification -> self-check
python run.py --method agent --input data/submission/inputs.jsonl \
  --output outputs/agent_raw.jsonl --top-k 12 --max-workers 3 --tag postblind_agent

# ablation: только BM25 top-12, без табличной стадии (так и был выполнен прогон)
python run.py --method agent --input data/submission/inputs.jsonl \
  --output outputs/agent_ablation_simple_postblind.jsonl --retrieval simple \
  --max-workers 3 --tag postblind_ablation_simple

# вариант «без self-check»: черновик verification пишется в prediction; в отчёте
# этот ablation получен из логов основного прогона без дополнительных вызовов
python run.py --method agent --input data/submission/inputs.jsonl \
  --output outputs/agent_ablation_no_selfcheck.jsonl --skip-self-check \
  --max-workers 3 --tag ablation_no_selfcheck

# robustness: 24 варианта (12 claims x 2 преобразования); повтор 2/3 — в отдельные файлы
python run.py --method agent --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions.jsonl --top-k 12 --max-workers 4 --tag robustness_run1
python run.py --method agent --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions_repeat2.jsonl --top-k 12 --max-workers 4 --tag robustness_run2
python run.py --method agent --input data/robustness/inputs.jsonl \
  --output data/robustness/predictions_repeat3.jsonl --top-k 12 --max-workers 4 --tag robustness_run3
```

Токены в командах не указываются: они берутся из окружения Harness
(`LLM_API_KEY`), как требует `.env.example`.

## Что проверить перед запуском

1. `python -m pytest -q` — тесты клиента, retrieval и валидаторов.
2. `python run.py --method agent --input data/submission/inputs.jsonl --dry-run` —
   валидация входов и полных текстов без вызова модели.
3. `python scripts/validate.py --kind input --path data/submission/inputs.jsonl`.

## Ограничения и технические сбои

- Технический отказ модели (HTTP/таймаут) не превращается в вердикт
  `insufficient`: запуск завершается ошибкой, запись не подменяется.
- `insufficient` в результатах — содержательное решение модели, а не сбой.
- В логах нет API-ключей, токенов и заголовков авторизации.
- Сырые ответы (`outputs/*_raw.jsonl`, `data/submission/*_raw.jsonl`) никогда не
  перезаписываются человеческими правками; исправления хранятся отдельно.
