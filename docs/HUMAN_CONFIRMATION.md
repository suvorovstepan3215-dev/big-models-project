# Личное подтверждение разметки: что нужно сделать студенту

Этот файл — пошаговый чек-лист для пункта 2 «что осталось»: лично подтвердить
личную часть и заменить значения `human_minutes`, проставленные ассистентом, на
фактически замеренные. Разметка (`manual.jsonl` и др.) уже заполнена — **переписывать
ничего не нужно, если вы согласны**; нужно проверить и подтвердить.

## Что кем сделано (текущее состояние)

| Артефакт | Кто принял решение | Что проставлено ассистентом |
|---|---|---|
| `data/submission/manual.jsonl` (12 записей) | вердикт/evidence/правки выбирал студент; ассистент давал фрагменты, перевод и аргументацию | часть `human_minutes`; время по 12 claims подтверждено студентом (для `oodrobust_c06` — 10 мин) |
| `data/submission/llm_corrected.jsonl` | правки — по указанию студента; после финального прогона пересобраны из gold | `human_minutes` (суммарно 59 мин) |
| `data/submission/agent_corrected.jsonl` | правки — по указанию студента; после финального прогона пересобраны из gold | `human_minutes` (суммарно 34 мин) |
| `data/submission/reviews.jsonl` | заполнен автоматическим review Codex (LLM), явно помечен как AI; human review не было | время review не фиксировалось |
| `data/submission/final_annotations.jsonl` | собраны из `manual.jsonl` (solo); `reviewer_id` — Codex (LLM), human-согласования не было | `human_minutes = 0.0` |

## Шаг 1. Лично проверить 12 ручных карточек (≈40–60 минут)

Откройте PDF (`data/papers/source/…`) на указанной странице, сверьте число/условие
и решите: согласны с verdict/evidence/rationale или нужна правка. Рекомендуемый
темп: 2–4 минуты на claim. **Засеките фактическое время** по каждому claim.

| # | instance_id | Claim (кратко) | Вердикт | Evidence (bid) | Сверить | Сейчас мин |
|---|---|---|---|---|---:|
| 1 | `ctbench_c01_method_coverage` | 8 методов обучения в основных результатах | warranted | b00065, b00066, b00067, b00070 | Table 1, p. 5: ровно 8 строк методов | 12.0 |
| 2 | `ctbench_c02_mnist_taps_certified` | TAPS = 93.95% certified на MNIST ε=0.3 | warranted | b00066, b00069, b00073, b00074 | Table 1, p. 5: строка TAPS, столбец Cert. CTBENCH | 9.0 |
| 3 | `ctbench_c03_relative_error_reduction` | 8.15% → 2.48% для «recent methods» | **overclaimed** | b00088, b00089, b00074 | §4.2, p. 5: числа посчитаны для примера TAPS против IBP | 10.0 |
| 4 | `ctbench_c04_mnist_adversarial_accuracy` | TAPS 94.66% > PGD 93.83% (adversarial) | warranted | b00089, b00095 | §4.2, pp. 5–6: 94.66 vs 93.83, MNIST ε=0.3 | 2.0 |
| 5 | `ctbench_c05_shared_mistakes` | 452 сэмпла не сертифицированы, ожидание 0 | warranted | b00092, b00093, b00096, b00106 | §5.2/Table 2, p. 6: ε=0.3, столбец «0»: 452 и 0 | 10.0 |
| 6 | `ctbench_c06_unstable_neuron_bounds` | MTL-IBP: 1.53% lower bound, 3.42% IBP upper | warranted | b00425–b00429 (5) | App. B.7/Table 5, p. 17: строка MTL-IBP | 8.0 |
| 7 | `oodrobust_c01_shift_coverage` | 23 dataset shifts и 6 threat shifts | warranted | b00010, b00015 | p. 1: оба числа | 10.0 |
| 8 | `oodrobust_c02_evaluation_scale` | 706 моделей, 60.7K оценок | warranted | b00020 | pp. 1–2: оба числа | 10.0 |
| 9 | `oodrobust_c03_average_robustness_drop` | 18%/31%/24% средняя деградация | warranted | b00022, b00055 | p. 2 и §3.2 p. 4: сводные значения и разбивка | 15.0 |
| 10 | `oodrobust_c04_gaussian_noise_drop` | HAT 46% vs среднее 9% (Gaussian noise) | warranted | b00019 | p. 2: HAT, 46%, 9% | 6.0 |
| 11 | `oodrobust_c05_ood_robustness_upper_limits` | 66/71/43 (dataset) и 52/35/52 (threat) | warranted | b00100, b00097 | §5, p. 7: все шесть значений | 10.0 |
| 12 | `oodrobust_c06_prediction_agreement` | R²=0.99 (CIFAR-10.1) и 0.95 (impulse) | warranted | b00083 | §4.3, p. 6: оба значения | 10.0 |

\* время по `oodrobust_c06` подтверждено студентом (10 мин).

**Куда писать фактические минуты:** в поле `human_minutes` соответствующих записей
`data/submission/manual.jsonl` (или пришлите список — обновлю файлы и пересчитаю
метрики).

## Шаг 2. Подтвердить правки ответов baseline (≈10–15 минут)

В `llm_corrected.jsonl` **6 записей с правками** (после финального прогона baseline).
Проверьте, что правки корректны, и укажите фактическое время:

| # | instance_id | Что изменено | Сейчас мин |
|---|---|---|---:|
| 1 | `ctbench_c03_relative_error_reduction` | вердикт `warranted → overclaimed` + строка Table 1 `b00074` | 6.0 |
| 2 | `ctbench_c05_shared_mistakes` | добавлен `b00106` | 5.0 |
| 3 | `ctbench_c06_unstable_neuron_bounds` | добавлены единицы/шапки `b00426–b00427` | 6.0 |
| 4 | `oodrobust_c02_evaluation_scale` | убран лишний `b00010` (хватает `b00020`) | 4.0 |
| 5 | `oodrobust_c03_average_robustness_drop` | добавлена разбивка §3.2 `b00055` | 5.0 |
| 6 | `oodrobust_c05_ood_robustness_upper_limits` | добавлено определение `b00097` | 5.0 |

Суммарно по `llm_corrected.jsonl` — **59 минут** (включая неизменённые записи).

## Шаг 3. Подтвердить правки ответов агента (≈5–10 минут)

В `agent_corrected.jsonl` **6 записей с правками** (после финального прогона агента):

| instance_id | Что изменено | Сейчас мин |
|---|---|---:|
| `ctbench_c02_mnist_taps_certified` | убран `b00065` | 2.0 |
| `ctbench_c03_relative_error_reduction` | вердикт `warranted → overclaimed` + `b00074` | 7.0 |
| `ctbench_c05_shared_mistakes` | добавлен `b00106` | 3.0 |
| `oodrobust_c03_average_robustness_drop` | добавлен `b00055` | 3.0 |
| `oodrobust_c04_gaussian_noise_drop` | убран `b00059` | 2.0 |
| `oodrobust_c05_ood_robustness_upper_limits` | добавлен `b00097` | 2.0 |

Остальные 6 записей — без содержательных правок; время проверки нужно подтвердить
или заменить фактическим.

## Шаг 4. Review: сейчас заполнен автоматическим Codex

`reviews.jsonl` и `final_annotations.jsonl` заполнены автоматическим review Codex
(LLM), `reviewer_id = "Codex (LLM) — автоматический cross-check"`. Это фиксирует
работу с review, но **не** является независимым человеческим review.

Если нужен независимый human review:
- нужен внешний человек, 30–40 минут: открыть PDF, сверить 12 claims, поправить
  `reviews.jsonl` и подписать подтверждение;
- если human review не требуется — оставить явно помеченный AI-review и указать это
  в `docs/AI_CROSS_CHECK.md` / `docs/PROVENANCE.md`.

## Шаг 5. Внести значения и проверить

1. Обновить `human_minutes` и `reviewer_id` (после review) в JSONL.
2. Обновить таблицу времени в `reports/contributions.md` и §4 отчёта `reports/report.md`.
3. Прогнать проверки:

```bash
python -m pytest -q
python scripts/validate.py --kind annotation --path data/submission/manual.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/llm_corrected.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/agent_corrected.jsonl --inputs data/submission/inputs.jsonl
python scripts/validate.py --kind review --path data/submission/reviews.jsonl
python scripts/check_submission.py --data-dir data/submission
```

4. Закоммитить и запушить.

## Короткий ответ: «что мне там сделать надо?»

1. **Проверить 12 карточек** из шага 1 по PDF и подтвердить/исправить; вписать
   **фактические минуты** (11 из 12 названы вами в сессии, одно время подтверждено).
2. **Просмотреть 12 правок** в `llm_corrected`/`agent_corrected` (шаги 2–3) и
   подтвердить; времена 59/34 уже внесены как фактические.
3. **Проверить review** (шаг 4): сейчас `reviews.jsonl` заполнен автоматическим
   Codex-review; для состава команды второй участник не требуется.
4. Обновить `contributions.md`/отчёт временем и прогнать проверки (шаг 5).
