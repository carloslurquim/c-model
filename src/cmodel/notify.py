"""Desktop notification with a stderr fallback."""

import shutil
import subprocess
import sys

from .capabilities import require_cap


def send(title: str, message: str) -> None:
    require_cap("notify")
    executable = shutil.which("notify-send")
    if executable:
        subprocess.run([executable, title, message], check=False)
    else:
        print(f"{title}: {message}", file=sys.stderr)
