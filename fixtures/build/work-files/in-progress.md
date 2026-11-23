# Export the reading list as CSV

Status: in progress
Step: task 2, waiting for sign-off before the endpoint change
Branch: feat/reading-list-csv
Approved: goal, decisions, risks and three tasks, 2026-11-15

## Goal
Readers can download their reading list as a CSV file from the list page.
Done when the file holds one row per book (title, author, date added) and the
list page is otherwise unchanged.
Out of scope: importing a list from CSV, and export formats other than CSV.

## Decisions
Chosen: a `format=csv` option on the existing list endpoint. One query and one permission check to test.
Rejected: a separate export endpoint. It would repeat the list query and its permission check.
- Columns: title, author and date added, the ones the list page shows.
- Dates: ISO 8601, so spreadsheets sort them.

## Risks
- Task 2: blast radius. The list endpoint has 2 callers (list page, mobile client) and 4 tests.

## Tasks
- [x] CSV rows hold title, author and date added. Test: tests/test_export.py::test_rows_hold_the_listed_columns
- [ ] The list endpoint returns CSV when asked and JSON otherwise. Test: tests/test_list_api.py::test_format_csv. Sign-off: changes a public endpoint
- [ ] The list page links to the download. Test: tests/test_list_page.py::test_download_link

## Checkpoint
Done: task 1, CSV rows. Next: sign-off on task 2, then its failing test. Blocked: sign-off.
Last check: pytest tests/test_export.py -q -> 3 passed, 2026-11-16.
