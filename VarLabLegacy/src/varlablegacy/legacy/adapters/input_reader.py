"""Stage-1 input reader protocol (VarLabLegacy, V3 step 5b; replaces the MySQL `adapters/db.py`).

The legacy code read each month's update-cell rows from MySQL. Here a reader returns them for a date range in the
raw update-cell shape (`meetingDate` timestamp, the date column, then one float column per input, all under the
code's own names); `families.inputs.UpdateCellSource` post-processes them exactly as before. The DBLab
implementation is `varlablegacy.dblab_input.DBLabReader`.
"""
from __future__ import annotations

from datetime import date
from typing import Protocol

import pandas as pd


class InputReader(Protocol):
    def update_cell(self, start: date, end: date) -> pd.DataFrame: ...
