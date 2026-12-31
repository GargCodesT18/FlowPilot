"""Execute the six offline lessons in memory with fresh ai-backend kernels."""

import asyncio
import os
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

GUARD = """
import sys
from pathlib import Path
assert Path(sys.prefix).name == 'ai-backend'
def offline_only(event, args):
    if event == 'socket.connect' and args[1][0] not in ('127.0.0.1', '::1'):
        raise RuntimeError('External connection disabled')
sys.addaudithook(offline_only)
"""


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    root = Path(__file__).resolve().parents[1]
    for key in list(os.environ):
        if key.startswith(("OPENROUTER_", "FLOWPILOT_", "PAYPAL_", "SUPABASE_")):
            del os.environ[key]
    os.environ["IPYTHONDIR"] = str(root / ".local/ipython")
    for number in range(1, 7):
        (path,) = (root / "notebooks").glob(f"{number:02}-*.ipynb")
        book = nbformat.read(path, as_version=4)
        for cell in book.cells:
            if cell.cell_type == "code" and "OPENROUTER_API_KEY" in cell.source:
                prefix, branch = cell.source.split("if LIVE:\n")
                if "LIVE = False" not in prefix:
                    raise ValueError("Expected offline configuration")
                cell.source = prefix + branch.split("else:\n    ")[1]
        book.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
        NotebookClient(book, kernel_name="ai-backend", timeout=120).execute(
            cwd=str(path.parent)
        )
        print(path.name, "offline passed", flush=True)


if __name__ == "__main__":
    main()
