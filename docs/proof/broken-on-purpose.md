# Broken on purpose

A test is only worth something when it fails at the right moment. So five protections were taken out, one after the other, in a copy of the backend, and the tests ran again. Last run: 2026-12-25, with `python -m scripts.break_on_purpose --write`.

## 1. The lock and the check constraint of the stock

Bookings read the stock without locking its rows, and the database accepts more than the company owns.

- Noticed by: `test_two_people_look_at_the_last_tent_at_the_same_moment`
- What it said: `AssertionError: assert Counter({'booked': 2}) == {'booked': 1, 'not free': 1}`
- Also failed: `test_with_only_the_check_constraint_gone_50_customers_still_cannot_overbook`, `test_without_the_lock_the_check_constraint_still_refuses`
- `tests/test_stock.py`: 3 failed, 7 passed in 15.31s

## 1b. The same, and the second look at the stock while booking

A new booking also looks a second time, right before it writes. By then it holds the row that counts the order numbers, so only one booking gets that far at a time. This is why the test with 50 new bookings stays green in the first break. Here the second look is gone, too.

- Noticed by: `test_50_customers_at_once_never_get_more_tents_than_we_own`
- What it said: `AssertionError: assert Counter({'not... 'booked': 9}) == {'booked': 2, 'not free': 48}`
- Also failed: `test_two_people_look_at_the_last_tent_at_the_same_moment`, `test_with_only_the_lock_gone_50_customers_still_cannot_overbook`, `test_with_only_the_check_constraint_gone_50_customers_still_cannot_overbook`, `test_50_customers_with_other_items_and_days_never_wait_for_each_other_in_a_circle`, `test_without_the_lock_the_check_constraint_still_refuses`
- `tests/test_stock.py`: 6 failed, 4 passed in 15.20s

## 2. The unique payment reference

The ledger accepts two entries with the same reference of the payment provider.

- Noticed by: `test_two_different_messages_about_the_same_payment_are_counted_once`
- What it said: `AssertionError: assert 3 == 1`
- Also failed: `test_a_cancelled_order_frees_everything_and_sends_the_money_back_once`, `test_the_check_on_the_page_may_run_at_the_same_moment_as_the_job`, `test_expired_and_paid_in_any_order_end_in_the_same_state[True]`, `test_settling_again_changes_nothing`
- `tests/test_payments.py`: 5 failed, 28 passed in 15.17s

## 3. The second wall between customers

The rules of the database for the portal ask for the company only, not for the customer any more.

- Noticed by: `test_the_portal_role_only_sees_the_rows_of_its_own_customer`
- What it said: `assert [222, 245] == [222]`
- Also failed: `test_the_portal_role_cannot_change_anything_and_writes_only_to_its_own_thread`
- `tests/test_walls.py`: 2 failed, 19 passed in 13.86s

## 4. The check of the price on the server

The step to the payment takes the amount that the browser sends.

- Noticed by: `test_a_price_from_the_browser_never_counts`
- What it said: `AssertionError: assert 100 == (Decimal('2272.66') * 100)`
- `tests/test_booking.py`: 1 failed, 21 passed in 14.12s

## 5. The unique number of a crew report

A report that arrives twice is written down twice.

- Noticed by: `test_a_delivery_that_is_sent_twice_counts_once`
- What it said: `AssertionError: assert ['saved', 'sa...ved', 'saved'] == ['known', 'kn...own', 'known']`
- Also failed: `test_the_same_report_at_the_same_moment_counts_once`
- `tests/test_road.py`: 2 failed, 28 passed in 13.83s

## Only one of the two protections of the stock

The lock and the check constraint belong together. With only one of them gone, nobody gets a tent that does not exist. Two tests of the normal suite take out one of them each: `test_with_only_the_lock_gone_50_customers_still_cannot_overbook` and `test_with_only_the_check_constraint_gone_50_customers_still_cannot_overbook`.

## Everything in its place

The same five files of tests in a copy without any change: 116 passed in 19.14s.
