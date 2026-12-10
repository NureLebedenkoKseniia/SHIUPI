# Матриця T0/T1 × M1–M3

R0 = lab02-implemented (b8910aa). T0 = tests/ з lab02-implemented (87 випадків). T1 = tests/ з 583db8d (95 випадків).
Мутації від R0: M1 = exp/m1 (1b7026e), M2 = exp/m2 (c17e657), M3 = exp/m3 (aca6ee7). Логи: run-<версія>-<набір>.log.

| Версія | T0 | T1 | Доказ |
|---|---|---|---|
| R0 | 87 passed | 95 passed | run-R0-T0.log, run-R0-T1.log |
| M1. Повторне відкриття REJECTED → SUBMITTED | виявив (2 failed) | виявив (2 failed) | test_rejected_cannot_return_to_submitted_409: `assert 200 == 409`; GET дає SUBMITTED; test_transition_matrix_all_36_cells[REJECTED-SUBMITTED] |
| M2. Частковий PATCH контактів | виявив (1 failed) | виявив (1 failed) | test_patch_email_taken_by_other_active_409: відповідь 409, але після GET `applicant_phone` +380671112233 замість +380501234567, `applicant_email` без змін |
| M3. Ім'я з апострофом | виявив (1 failed) | виявив (1 failed) | test_apostrophe_name_round_trip: `sqlite3.OperationalError: near "Brien": syntax error`; «Save button» створюється з 201 |

MS(T0) = 3/3 = 100 %, MS(T1) = 3/3 = 100 %.
