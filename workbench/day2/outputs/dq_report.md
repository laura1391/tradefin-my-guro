# buyers 정제 전·후 비교 (dq_report)

- 입력: `data/checkpoints/d2_start.xlsx` › buyers (150행 × 28열), 읽기만 함
- 출력: `workbench/day2/outputs/d2_buyers_clean.csv` (150행 × 25열)
- 규칙: `workbench/day2/rules/정제규칙.md` 1~7칸 · 코드: `scripts/clean_buyers.py`

## 1. 규칙별 처리 결과

- 1. 통화: 표기 9종 → 4종, 바뀐 행 38건
- 2. 숫자 변환: 문자 금액 13건 → 숫자 (ar_balance·ar_current·ar_1_30)
- 4. 단위 의심: unit_flag=1 1건 ['B072'] → ar_balance ÷1,000
- 5. 자본잠식: neg_equity=1 2건 ['B013', 'B048']
- 3. 결측: fin_missing=1 47건, 비율 4열 중위수 대체
- 6. 국가위험: '-'/빈칸 57건 → country_risk=0, crc_unclassified=1
- 7. 환율: 기준일 2026-08-31 환산, lag30 = 2026-07-31 ÷ 2026-07-02 − 1

## 2. 플래그

| 플래그 | 1인 행 |
|---|---|
| fin_missing | 47 |
| neg_equity | 2 |
| crc_unclassified | 57 |
| unit_flag | 1 |

## 3. 결측 대체 (비율 4열)

| 열 | 대체 전 결측 | 채운 수 | 중위수 |
|---|---|---|---|
| current_ratio | 39 | 39 | 1.4218 |
| debt_to_equity | 36 | 34 | 1.4579 |
| dso_buyer | 39 | 39 | 66.4395 |
| op_margin | 37 | 37 | 0.0654 |

## 4. 환율

| 통화 | 1통화당 USD | fx_chg_30d | fx_chg_30d_lag30 | 행 수 |
|---|---|---|---|---|
| USD | 1.0 | -0.0477 | -0.0658 | 110 |
| EUR | 1.161703 | -0.0396 | -0.06 | 23 |
| CNY | 0.148818 | -0.0433 | -0.0606 | 7 |
| JPY | 0.00626 | -0.0512 | -0.0556 | 10 |

## 5. 정제 후 남은 결측

| 열 | 결측 |
|---|---|
| avg_days_late | 11 |
| late_ratio | 11 |
| dpd_trend | 55 |
| dispute_ratio | 11 |
| debt_to_equity | 2 |

## 6. 잔액과 연령 구간 합 불일치 (정제 후)

| buyer_id | amt_num | bucket_sum |
|---|---|---|
| B141 | 47000.0 | 47030.0 |

## 7. 정제 전 프로파일 (buyers 원본)

| 열 | 타입 구성 | 결측 | 고유값 |
|---|---|---|---|
| buyer_id | str 150 | 0 | 150 |
| country_code | str 150 | 0 | 20 |
| region | str 150 | 0 | 6 |
| payment_method | str 150 | 0 | 7 |
| oecd_crc | int 93 / str 57 | 0 | 6 |
| currency | str 150 | 0 | 9 |
| ar_balance | int 140 / str 9 / float 1 | 0 | 100 |
| ar_current | int 148 / str 2 | 0 | 92 |
| ar_1_30 | int 148 / str 2 | 0 | 19 |
| ar_31_60 | float 150 | 0 | 8 |
| ar_61_90 | int 150 | 0 | 2 |
| ar_91p | int 150 | 0 | 5 |
| max_dpd | int 150 | 0 | 22 |
| avg_days_late_12m | float 139 | 11 | 73 |
| invoices_12m | int 150 | 0 | 33 |
| late_invoices_12m | int 150 | 0 | 14 |
| dispute_cnt_12m | int 150 | 0 | 9 |
| avg_dpd_last3m | float 117 | 33 | 49 |
| avg_dpd_prev3m | float 108 | 42 | 46 |
| current_assets | float 132 | 18 | 132 |
| current_liabilities | float 111 | 39 | 111 |
| total_liabilities | float 132 | 18 | 132 |
| equity | float 116 | 34 | 116 |
| accounts_receivable | float 111 | 39 | 111 |
| revenue | float 132 | 18 | 132 |
| operating_income | float 113 | 37 | 112 |
| credit_limit_usd | int 150 | 0 | 19 |
| late_30d | int 150 | 0 | 2 |

## 8. 정제 후 프로파일 (d2_buyers_clean.csv)

| 열 | 타입 구성 | 결측 | 고유값 |
|---|---|---|---|
| buyer_id | str 150 | 0 | 150 |
| payment_method | str 150 | 0 | 7 |
| ccy_clean | str 150 | 0 | 4 |
| amt_num | float 150 | 0 | 100 |
| ar_balance_usd | float 150 | 0 | 100 |
| pct_current | float 150 | 0 | 19 |
| pct_ar_31p | float 150 | 0 | 8 |
| pct_91plus | float 150 | 0 | 2 |
| max_dpd | int 150 | 0 | 22 |
| avg_days_late | float 139 | 11 | 73 |
| late_ratio | float 139 | 11 | 46 |
| dpd_trend | float 95 | 55 | 60 |
| dispute_ratio | float 139 | 11 | 38 |
| current_ratio | float 150 | 0 | 111 |
| debt_to_equity | float 148 | 2 | 115 |
| dso_buyer | float 150 | 0 | 111 |
| op_margin | float 150 | 0 | 113 |
| fin_missing | int 150 | 0 | 2 |
| neg_equity | int 150 | 0 | 2 |
| country_risk | int 150 | 0 | 6 |
| crc_unclassified | int 150 | 0 | 2 |
| unit_flag | int 150 | 0 | 2 |
| fx_chg_30d | float 150 | 0 | 4 |
| fx_chg_30d_lag30 | float 150 | 0 | 4 |
| late_30d | int 150 | 0 | 2 |

## 9. 규칙 문서에 없어 코드에서 정한 정의 (확인 필요)

| 열 | 정의 |
|---|---|
| amt_num | 정제·단위 보정 후 ar_balance(청구 통화) |
| pct_current · pct_ar_31p · pct_91plus | 각각 ar_current, ar_31_60+ar_61_90+ar_91p, ar_91p를 연령 구간 5개 합으로 나눔. 잔액 0이면 0 |
| avg_days_late | avg_days_late_12m 그대로 |
| late_ratio · dispute_ratio | late_invoices_12m · dispute_cnt_12m ÷ invoices_12m. 건수 0이면 빈칸 |
| dpd_trend | avg_dpd_last3m − avg_dpd_prev3m(양수 = 악화). 둘 중 하나라도 빈칸이면 빈칸 |
