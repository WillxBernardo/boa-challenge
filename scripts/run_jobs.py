#!/usr/bin/env python3
"""Run the Boa jobs listed in the manifest, one at a time and in order.

Jobs whose output file already exists are skipped unless --force is given.
Credentials are read from BOA_USER and BOA_PASSWORD, which may be set in the
environment or in a .env file at the repository root.
"""

import argparse
import logging
import os
import socket
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import yaml
from boaapi.boa_client import BoaClient
from boaapi.status import CompilerStatus, ExecutionStatus
from boaapi.util import BoaException, fetch_url

ROOT = Path(__file__).resolve().parent.parent
QUERIES_DIR = ROOT / "queries"
OUTPUT_DIR = ROOT / "data" / "raw"

# boa-api 0.1.14 still defaults to boa.cs.iastate.edu, which no longer responds.
BOA_ENDPOINT = "https://boalang.org/boa/?q=boa/api"
JOB_PAGE = "https://boalang.org/boa/?q=boa/job/{}"

# Boa lists the full version of a dataset without a suffix.
TIER_SUFFIX = {"small": " (small)", "medium": " (medium)", "full": ""}

POLL_SECONDS = 10
MAX_POLL_FAILURES = 6
NETWORK_TIMEOUT_SECONDS = 120

log = logging.getLogger("run_jobs")


class ConfigError(Exception):
    """The manifest or the credentials are missing or invalid."""


class JobFailed(Exception):
    """A job ended without producing a usable output."""


class ConnectionLost(Exception):
    """The state of a submitted job is unknown, so no other job may start."""


@dataclass(frozen=True)
class Job:
    name: str
    query: Path
    dataset: str
    output: Path
    enabled: bool


def describe(error):
    """Return a readable message; boa-api often keeps the detail in the cause."""
    cause = error.__cause__
    detail = getattr(cause, "faultString", None) or cause or error
    return str(detail) or type(error).__name__


# Configuration


def resolve_inside(value, directory, label):
    path = (ROOT / value).resolve()
    if directory not in path.parents:
        raise ConfigError(f"{label}: path must be inside {directory.relative_to(ROOT)}/")
    return path


def parse_job(entry, position):
    label = f"job #{position}"
    if not isinstance(entry, dict):
        raise ConfigError(f"{label}: expected a mapping")
    for key in ("name", "query", "dataset", "tier", "output"):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise ConfigError(f"{label}: '{key}' is required and must be text")
    label = f"job '{entry['name']}'"
    if not isinstance(entry.get("enabled"), bool):
        raise ConfigError(f"{label}: 'enabled' is required and must be true or false")
    if entry["tier"] not in TIER_SUFFIX:
        raise ConfigError(f"{label}: 'tier' must be one of {', '.join(TIER_SUFFIX)}")

    job = Job(
        name=entry["name"],
        query=resolve_inside(entry["query"], QUERIES_DIR, label),
        dataset=entry["dataset"] + TIER_SUFFIX[entry["tier"]],
        output=resolve_inside(entry["output"], OUTPUT_DIR, label),
        enabled=entry["enabled"],
    )
    if job.enabled and not job.query.is_file():
        raise ConfigError(f"{label}: query file not found: {entry['query']}")
    return job


def load_manifest(path):
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(f"cannot read manifest {path}: {error}") from error
    entries = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ConfigError(f"{path}: expected a non-empty 'jobs' list")

    jobs = [parse_job(entry, i) for i, entry in enumerate(entries, start=1)]
    for field in ("name", "output"):
        values = [getattr(job, field) for job in jobs]
        if len(set(values)) != len(values):
            raise ConfigError(f"{path}: two jobs share the same '{field}'")
    return jobs


def load_env_file(path):
    """Set variables from KEY=VALUE lines without replacing existing ones."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


def read_credentials():
    load_env_file(ROOT / ".env.local")
    load_env_file(ROOT / ".env")
    missing = [k for k in ("BOA_USER", "BOA_PASSWORD") if not os.environ.get(k)]
    if missing:
        raise ConfigError(
            f"missing Boa credentials: {', '.join(missing)}. Set them in the "
            "environment, or copy .env.example to .env and fill it in."
        )
    return os.environ["BOA_USER"], os.environ["BOA_PASSWORD"]


# Execution


def refresh(handle):
    """Update the job status, tolerating short network failures."""
    for attempt in range(1, MAX_POLL_FAILURES + 1):
        try:
            handle.refresh()
            return
        except Exception as error:
            log.warning(
                "  status check failed (%d/%d): %s",
                attempt, MAX_POLL_FAILURES, describe(error),
            )
            if attempt < MAX_POLL_FAILURES:
                time.sleep(POLL_SECONDS)
    raise ConnectionLost(f"lost contact with Boa job {handle.id}; check it on the website")


def wait_for(handle):
    """Poll until the job ends, logging each status change."""
    last = None
    while True:
        status = (handle.compiler_status, handle.exec_status)
        if status != last:
            log.info("  compilation: %s | execution: %s", *(s.name.lower() for s in status))
            last = status
        if not handle.is_running():
            return
        time.sleep(POLL_SECONDS)
        refresh(handle)


def check_result(handle):
    if handle.compiler_status is not CompilerStatus.FINISHED:
        try:
            errors = handle.get_compiler_errors()
        except Exception as error:
            errors = f"details unavailable: {describe(error)}"
        raise JobFailed(f"compilation failed: {errors}")
    if handle.exec_status is not ExecutionStatus.FINISHED:
        raise JobFailed(f"execution failed; see {JOB_PAGE.format(handle.id)}")


def fetch_output(handle):
    """Return the output as bytes, checked against the size reported by Boa.

    JobHandle.output() is not used because the server's job.output method now
    requires a second argument, which boa-api 0.1.14 does not send. The value
    of that argument does not affect the result.
    """
    server = handle.client.server
    expected = int(server.job.outputsize(handle.id))
    if expected == 0:
        raise JobFailed("the output is empty")
    # When the file is unavailable, Boa returns a message instead of a URL,
    # and fetch_url raises a BoaException containing that message.
    content = fetch_url(server.job.output(handle.id, ""))
    if len(content) != expected:
        raise JobFailed(f"incomplete download: got {len(content)} of {expected} bytes")
    return content


def download(handle, path):
    """Save the output; the final file only appears once it is complete."""
    try:
        content = fetch_output(handle)
    except JobFailed as error:
        raise JobFailed(f"{error} (Boa job {handle.id})") from error
    except Exception as error:
        raise JobFailed(
            f"could not download the output of Boa job {handle.id}: {describe(error)}"
        ) from error
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(content)
    partial.replace(path)


def run_job(client, job, datasets):
    # boa-api falls back to another dataset when given None, so check first.
    if job.dataset not in datasets:
        raise JobFailed(
            f"dataset '{job.dataset}' not found. Available: {', '.join(sorted(datasets))}"
        )
    source = job.query.read_text(encoding="utf-8")
    start = time.monotonic()
    try:
        handle = client.query(source, datasets[job.dataset])
    except BoaException as error:
        raise JobFailed(f"submission rejected: {describe(error)}") from error
    except Exception as error:
        raise ConnectionLost(
            f"submission interrupted ({describe(error)}); check the job list on the "
            "Boa website before running again"
        ) from error

    log.info("  submitted as Boa job %s", handle.id)
    try:
        wait_for(handle)
    except KeyboardInterrupt:
        log.warning("  interrupted; asking Boa to stop job %s", handle.id)
        try:
            handle.stop()
        except Exception as error:
            log.error("  could not stop job %s: %s", handle.id, describe(error))
        raise
    check_result(handle)
    download(handle, job.output)
    log.info(
        "  done in %.0fs, saved to %s (%d bytes)",
        time.monotonic() - start, job.output.relative_to(ROOT), job.output.stat().st_size,
    )


def filter_by_name(jobs, names):
    """Keep only the named jobs, in manifest order; no names means all jobs."""
    if not names:
        return jobs
    known = [job.name for job in jobs]
    unknown = [name for name in names if name not in known]
    if unknown:
        raise ConfigError(
            f"unknown job(s): {', '.join(unknown)}. Available: {', '.join(known)}"
        )
    return [job for job in jobs if job.name in names]


def select_pending(jobs, force):
    pending = []
    for job in jobs:
        if not job.enabled:
            log.info("[%s] disabled, skipping", job.name)
        elif job.output.exists() and not force:
            log.warning(
                "[%s] output already exists, skipping: %s (use --force to run again)",
                job.name, job.output.relative_to(ROOT),
            )
        else:
            pending.append(job)
    return pending


def connect():
    user, password = read_credentials()
    client = BoaClient(endpoint=BOA_ENDPOINT)
    try:
        client.login(user, password)
    except Exception as error:
        raise ConfigError(f"could not log in to Boa at {BOA_ENDPOINT}: {describe(error)}") from error
    return client


def run_all(client, jobs, keep_going):
    """Run the jobs in order and return the names of those that failed."""
    datasets = {d["name"].strip(): d for d in client.datasets()}
    failed = []
    for i, job in enumerate(jobs):
        log.info("[%s] %s on %s", job.name, job.query.relative_to(ROOT), job.dataset)
        try:
            run_job(client, job, datasets)
        except JobFailed as error:
            log.error("[%s] %s", job.name, error)
            failed.append(job.name)
            if not keep_going:
                remaining = len(jobs) - i - 1
                if remaining:
                    log.error("stopping; %d job(s) not run (see --keep-going)", remaining)
                break
    return failed


def parse_args():
    parser = argparse.ArgumentParser(description="Run the Boa jobs listed in the manifest.")
    parser.add_argument("--manifest", type=Path, default=ROOT / "jobs.yaml")
    parser.add_argument("--only", nargs="+", metavar="NAME",
                        help="run only the jobs with these names")
    parser.add_argument("--force", action="store_true",
                        help="run jobs even if their output already exists")
    parser.add_argument("--keep-going", action="store_true",
                        help="continue with the next job after a failure")
    return parser.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    socket.setdefaulttimeout(NETWORK_TIMEOUT_SECONDS)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        jobs = filter_by_name(load_manifest(args.manifest), args.only)
        pending = select_pending(jobs, args.force)
        if not pending:
            log.info("nothing to run")
            return 0
        client = connect()
    except ConfigError as error:
        log.error("%s", error)
        return 2

    try:
        failed = run_all(client, pending, args.keep_going)
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        log.error("aborting: %s", describe(error))
        return 1
    finally:
        try:
            client.close()
        except Exception:
            log.debug("logout failed", exc_info=True)

    if failed:
        log.error("failed: %s", ", ".join(failed))
        return 1
    log.info("all jobs finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
