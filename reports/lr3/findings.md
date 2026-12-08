# Реєстр висновків AI і сканера

| # | Джерело | Версія | Твердження | Статус | Доказ |
|---|---|---|---|---|---|
| 1 | AI | R0 | Рядок schemas.py:126 (порожня причина → null) не покрито T0 | підтверджено | coverage-t0.txt: Missing 126; coverage-t1.txt: 100 % schemas.py |
| 2 | AI | R0 | Блокування контактів T0 перевіряє лише для APPROVED | підтверджено | tests/test_changes.py: лише test_patch_contacts_in_approved_409_unchanged |
| 3 | AI | R0 | Атомарність каскаду ADOPTED при збої не перевірено | підтверджено | у T0 немає тесту з примусовим збоєм; новий тест проходить на R0 |
| 4 | AI | M1 | Причина M1 — пара (REJECTED, SUBMITTED) у ALLOWED, а не помилка порядку перевірок | підтверджено | m1-fix.diff (−1 рядок); той самий тест: failed → passed |
| 5 | AI | M3 | Причина M3 — підстановка applicant_name у текст SQL f-рядком | підтверджено | m3-fix.diff; OperationalError → 1 passed |
| 6 | AI | M2 | Атомарність відновлює одна транзакція з перевіркою пошти до будь-якого UPDATE | підтверджено аналізом шляху даних | на R0 перевірка _active_email_taken виконується до єдиного UPDATE у BEGIN IMMEDIATE |
| 7 | Bandit | R0 | Повідомлень немає | — | bandit-r0.json: 0 results |
| 8 | Bandit | M3 | B608 hardcoded_sql_expressions, app/services.py:103, MEDIUM/MEDIUM | підтверджено | bandit-m3.json; рядок збігається з місцем мутації |
| 9 | Bandit | M3-fixed | Повідомлень немає | — | bandit-m3-fixed.json: 0 results |
| 10 | AI | T1 | Тест паралельних подань доводить відсутність гонки | не перевірено | тест показує лише результат двох потоків; без гонки він теж пройде |

Точність: AI — TP 6 / (6 + 0) = 100 %, неперевірених 1; Bandit — TP 1 / (1 + 0) = 100 %.
