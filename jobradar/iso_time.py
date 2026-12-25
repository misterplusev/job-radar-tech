"""Parse UTC offsets and PostgreSQL variable-width microseconds on Python 3.10+."""
from datetime import datetime
import re


def read_timestamp(value, *, require_offset=True):
    if not isinstance(value, str):
        raise ValueError("Missing timestamp")
    stamp = value[:-1] + "+00:00" if value.endswith("Z") else value
    match = re.fullmatch(r"(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d)\.(\d{1,6})([+-]\d\d:\d\d)?", stamp)
    if match:
        stamp = match[1] + "." + match[2].ljust(6, "0") + (match[3] or "")
    result = datetime.fromisoformat(stamp)
    if require_offset and result.tzinfo is None:
        raise ValueError("Timezone required for a retry deadline")
    return result
