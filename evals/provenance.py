"""What a run must record to be reproduced, and to refuse a resume that would mix two setups."""

from __future__ import annotations

import hashlib
import platform
import subprocess
from collections.abc import Callable, Iterable, Mapping
from importlib.metadata import version as package_version
from pathlib import Path

import ollama

from evals.cases import DATASETS_DIR
from evals.judges import is_cloud
from refundtrail.agent import SIGNED_IN_TEMPLATE
from refundtrail.config import DEFAULT_TODAY, Settings
from refundtrail.contracts import RunMeta
from refundtrail.prompts import prompt_hash

ROOT = Path(__file__).resolve().parent.parent
_PACKAGES = ("deepeval", "langchain", "langchain-ollama", "langgraph", "ollama", "pydantic")
# Tools that only read finished runs or build datasets (the dataset has its own hash). Changing
# one of them can't change a score, so it mustn't block a resume.
_NOT_SCORING = frozenset({"compare.py", "generate.py", "video.py", "rescore.py"})

# RunMeta is frozen and has no fields for these, so they live in `versions`.
AGENT_VERSION = "agent_version"
SELECTION = "selection"
CODE = "code_sha256"
DATASET = "dataset_sha256"
RESCORED_FROM = "rescored_from"
JUDGES = "judge_digests"
_AGENT_KEYS = (AGENT_VERSION, "signed_in_line", *_PACKAGES)


Digest = Callable[[Settings, str], str]


class WrongDate(ValueError):
    """The pinned date isn't the one the datasets' expected answers were computed for."""


def _sha256(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def code_sha256() -> str:
    """The agent's and the scoring code, as it is on disk (committed or not)."""
    files = [p for p in (ROOT / "src").rglob("*") if p.suffix in {".py", ".md"}]
    files += [p for p in (ROOT / "evals").glob("*.py") if p.name not in _NOT_SCORING]
    files += (ROOT / "evals" / "metrics").glob("*.py")
    return _sha256(sorted(files))


def dataset_path(set_name: str) -> Path:
    return DATASETS_DIR / f"{set_name}.jsonl"


def dataset_sha256(set_name: str) -> str:
    return hashlib.sha256(dataset_path(set_name).read_bytes()).hexdigest()


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def git_sha() -> str:
    return _git("rev-parse", "HEAD")


def git_dirty() -> bool:
    return bool(
        _git("status", "--porcelain", "--", "src", "evals", "pyproject.toml", ":!evals/results")
    )


def model_digest(settings: Settings, name: str) -> str:
    """The exact weights behind a model name, as the local Ollama knows them."""
    for model in ollama.Client(host=settings.ollama_base_url).list().models:
        if model.model == name:
            return model.digest or ""
    raise LookupError(f"Ollama has no model named {name!r}")


def judge_digests(settings: Settings, models: Iterable[str], digest: Digest) -> str:
    """The local judges' weights, as one string for `versions`. Cloud judges don't expose any."""
    return ", ".join(f"{m}@{digest(settings, m)}" for m in models if not is_cloud(m))


def check_date(settings: Settings) -> None:
    if settings.today != DEFAULT_TODAY:
        raise WrongDate(
            f"REFUNDTRAIL_TODAY is {settings.today}, but the datasets' expected answers are for "
            f"{DEFAULT_TODAY}"
        )


def run_versions(set_name: str, agent_version: str, selection: str, judges: str) -> dict[str, str]:
    return {
        "python": platform.python_version(),
        **{name: package_version(name) for name in _PACKAGES},
        AGENT_VERSION: agent_version,
        SELECTION: selection,
        DATASET: dataset_sha256(set_name),
        CODE: code_sha256(),
        JUDGES: judges,
        "git_dirty": str(git_dirty()).lower(),
        "signed_in_line": SIGNED_IN_TEMPLATE,
    }


def mismatches(
    meta: RunMeta, settings: Settings, digest: str, now: Mapping[str, str], *, agent: bool = True
) -> list[str]:
    """What changed since the run started. `agent=False` when it won't run the agent again."""
    pairs: list[tuple[str, object, object]] = [
        ("dataset", meta.versions.get(DATASET), now[DATASET]),
        ("code", meta.versions.get(CODE), now[CODE]),
        ("judge weights", meta.versions.get(JUDGES), now[JUDGES]),
        ("pinned date", meta.pinned_today, settings.today),
    ]
    if agent:
        pairs += [
            ("prompt", meta.prompt_hash, prompt_hash(now[AGENT_VERSION])),
            ("agent model", meta.agent_model, settings.agent_model),
            ("agent model digest", meta.agent_model_digest, digest),
            ("agent seed", meta.seed, settings.agent_seed),
        ]
        pairs += [(key, meta.versions.get(key), now[key]) for key in _AGENT_KEYS]
    return [name for name, before, after in pairs if before != after]
