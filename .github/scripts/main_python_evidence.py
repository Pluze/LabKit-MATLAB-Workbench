"""Find protected PR validation for the exact tree accepted by a main push."""
import json
import os
import subprocess
from pathlib import Path


def api(route):
    return json.loads(subprocess.check_output(["gh", "api", route], text=True))


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def evidence_name(number, base, tree):
    return f"verified-python-route-{number}-{base}-{tree}"


def find_evidence(repository, commit, before, tree, lookup):
    prefix = f"repos/{repository}"
    pulls = lookup(f"{prefix}/commits/{commit}/pulls")
    accepted = [pr for pr in pulls if pr["merge_commit_sha"] == commit and pr["merged_at"]
                and pr["base"]["ref"] == "main" and pr["base"]["sha"] == before
                and pr["head"]["repo"]["full_name"] == repository]
    if len(accepted) != 1:
        return None
    pr = accepted[0]
    head = pr["head"]["sha"]
    name = evidence_name(pr["number"], before, tree)
    runs = lookup(f"{prefix}/actions/workflows/ci.yml/runs"
                  f"?event=pull_request&status=success&head_sha={head}&per_page=10")
    for run in runs["workflow_runs"]:
        if (run["event"], run["conclusion"], run["head_sha"]) != ("pull_request", "success", head):
            continue
        if run["head_repository"]["full_name"] != repository or run["created_at"] > pr["merged_at"]:
            continue
        route = f"{prefix}/actions/runs/{run['id']}/artifacts?name={name}"
        if any(item["name"] == name and not item["expired"] and item["created_at"] <= pr["merged_at"]
               for item in lookup(route)["artifacts"]):
            return run["html_url"]
    return None


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    commit, before = event["after"], event["before"]
    value = None
    try:
        if (event["ref"] == "refs/heads/main" and git("rev-parse", "HEAD") == commit
                and git("show", "-s", "--format=%P", commit) == before):
            value = find_evidence(os.environ["GITHUB_REPOSITORY"], commit, before,
                                  git("rev-parse", "HEAD^{tree}"), api)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"Protected PR evidence unavailable ({type(error).__name__}); running native Python validation.")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"reuse={'true' if value else 'false'}", file=output)
    if value:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print(f"Reused the protected [PR Python route]({value}) for the identical main tree.", file=summary)


if __name__ == "__main__":
    main()
