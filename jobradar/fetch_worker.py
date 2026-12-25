"""Bounded provider subprocess. It fetches public careers data; it never publishes."""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def fetch_provider(provider, run_id: str, timeout: int = 180):
    from .models import Job
    from .observations import PartialBoard
    root = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory(prefix="jobradar-fetch-") as folder:
        request_file, output_file = Path(folder)/"request.json", Path(folder)/"jobs.json"
        opts = {k: v for k, v in vars(provider).items() if k != "slug" and not k.startswith("_")}
        request_file.write_text(json.dumps({"source": provider.source, "slug": provider.slug,
                                           "options": opts, "run_id": run_id}), encoding="utf-8")
        worker_vars = {
            "PATH","HOME","LANG","LC_ALL","TMPDIR","TMP","TEMP","SYSTEMROOT","WINDIR",
            "PYTHONUTF8","PYTHONIOENCODING","REQUESTS_CA_BUNDLE","SSL_CERT_FILE",
            "ABET_BASE_DIR","ABET_JOBS_RUN_ID","JOBRADAR_MODULE","JOBRADAR_FULL_REFRESH",
            "GITHUB_RUN_ID","GITHUB_ACTIONS","GITHUB_EVENT_NAME","GITHUB_REF",
            "WORKDAY_LISTINGS_ENABLED","WORKDAY_LISTINGS_FILE","BOSTON_EMPLOYER_SEARCH",
            "JOBRADAR_RETRY_DIR",
        }
        environment = {k:v for k,v in os.environ.items() if k in worker_vars}
        environment["WORKDAY_SOURCE_SECONDS"] = str(max(0.01, timeout - 5))
        result = subprocess.run([sys.executable, "-m", "jobradar.fetch_worker",
                                 str(request_file), str(output_file)], cwd=root, env=environment,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                timeout=timeout, text=True, encoding="utf-8")
        # These lines are structured and redacted by workday_http.emit().
        # Forward recovered attempts as well as failed ones. Full JSONL is
        # written directly to the cloud artifact directory by the child.
        for line in (result.stderr or "").splitlines():
            if line.startswith("[WORKDAY_HTTP] "):
                print(line, file=sys.stderr, flush=True)
        if result.returncode:
            raise RuntimeError(f"Provider subprocess failed (exit {result.returncode})")
        if output_file.stat().st_size > 64 * 1024 * 1024:
            raise RuntimeError("Provider output exceeds 64 MiB safety limit")
        payload = json.loads(output_file.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and payload.get("observation") == "partial":
            raise PartialBoard([Job(**r) for r in payload["jobs"]],
                               [Job(**r) for r in payload["untitled"]], payload["rejected"])
        return [Job(**row) for row in payload]


def main():
    if sys.platform == "linux":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    from .providers import build_providers
    request = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    providers = build_providers({request["source"]: [dict(slug=request["slug"], **request["options"])]})
    if len(providers) != 1:
        raise ValueError("Expected one configured provider")
    from .observations import PartialBoard
    try:
        payload = [job.to_row() for job in providers[0].fetch(request["run_id"])]
    except PartialBoard as partial:
        payload = {"observation": "partial", "jobs": [j.to_row() for j in partial.jobs],
                   "untitled": [j.to_row() for j in partial.untitled], "rejected": partial.rejected}
    # Partial and complete boards share the same bounded transfer budget.
    if request["source"] in ("greenhouse", "ashby", "lever"):
        groups = (payload,) if isinstance(payload, list) else (payload["jobs"], payload["untitled"])
        for rows in groups:
            for row in rows:
                if row.get("description"):
                    row.pop("description_raw", None)
                    row.pop("description_clean", None)
    Path(sys.argv[2]).write_text(json.dumps(payload), encoding="utf-8")


if __name__ == "__main__":
    main()
