# Status: done

- **Tests:** `uv run pytest` in a clean copy: `30 passed, 1 skipped in 0.38s`. The skipped test repeats the published results from the downloads. With `PARKRATE_DATA` set it ran too: `31 passed in 13.80s`.
- **Demo:** `uv run parkrate demo` (offline, under a second, writes `demo/index.html`). Looked at in desktop and phone widths.

| Criterion | Evidence |
|---|---|
| 1. Payments to paid share | `test_overlapping_payments_count_one_space_once`, `test_a_payment_inside_a_longer_one_adds_nothing`, `test_panel_is_the_share_of_spaces_paid_for`, and the check against the city's figure |
| 2. Only days a week old or more | `test_a_forecast_never_reads_the_last_six_days` |
| 3. Tested on later months | README results, `test_published_results_repeat_on_the_real_files` |
| 4. The published rule | `test_step_follows_the_band_and_the_legal_range` |
| 5. Effect without drift | `test_the_price_effect_is_separated_from_drift` |
| 6. Offline, labelled demo | `test_demo_is_self_contained_and_labelled`, `test_no_payment_or_block_records_are_shipped` |

## Known gaps

- The forecast's lead over a four-week average is not proven.
- The effect of a price rise is not proven, and effects under about one point are within the noise.
- Occupancy comes from payments, not from counted cars.
- The 80% range held 76% of the time.
