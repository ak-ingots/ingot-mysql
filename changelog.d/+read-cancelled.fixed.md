A `fetch_all` cancelled in the middle of its rows raised `SqlDatabaseError` in place of
the cancellation, or waited for the rest of them. It now ends at once.
