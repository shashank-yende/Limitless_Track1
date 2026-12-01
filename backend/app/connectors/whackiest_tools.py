"""AI-assistant tools for the wHACKiest commit convention and README generator (GitHub)."""
from .. import whackiest_github as wg
from .registry import S, tool


@tool("github_classify_commits", "github",
      "Classify a repository's recent commits with the wHACKiest convention (whack, unbreak, polish, brainwave, "
      "experiment, blueprint, scribble, tune, checkpoint) and suggest compliant messages.",
      {"repo": S("owner/name"), "limit": S("How many recent commits (default 8)", "integer")}, ["repo"])
def classify_commits(token, repo: str, limit: int = 8):
    return wg.classify_commits(token, repo, limit)


@tool("github_preview_readme", "github",
      "Analyse a repository (problem statement, code, dependencies) and draft a personalised README for it. "
      "Does not change the repository.", {"repo": S("owner/name")}, ["repo"])
def preview_readme(token, repo: str):
    res = wg.preview_readme(token, repo)
    return {**res, "readme": res["readme"][:6000]}


@tool("github_update_readme", "github",
      "Regenerate the repository's README with the wHACKiest generator and commit it (requires user approval).",
      {"repo": S("owner/name")}, ["repo"], write=True)
def update_readme(token, repo: str):
    return wg.update_readme(token, repo)


@tool("github_install_whackiest", "github",
      "Add the wHACKiest commit hooks and the README GitHub Action to a repository in one commit "
      "(requires user approval).",
      {"repo": S("owner/name"), "problem_statement": S("Optional hackathon problem statement to save")},
      ["repo"], write=True)
def install_whackiest(token, repo: str, problem_statement: str | None = None):
    return wg.install(token, repo, problem_statement)
