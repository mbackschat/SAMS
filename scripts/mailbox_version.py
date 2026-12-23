"""Software release of the installed SAMS scripts, independent of exchange storage."""

VERSION = "1.15.0"


def release_data(via_gh, limit):
    endpoint = "repos/mbackschat/SAMS/releases/latest"
    if via_gh:
        import subprocess
        return subprocess.check_output(["gh", "api", "--hostname", "github.com", endpoint],
                                       stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    request = Request("https://api.github.com/" + endpoint,
                      headers={"Accept": "application/vnd.github+json", "User-Agent": "SAMS"})
    try:
        with urlopen(request, timeout=5) as response:
            return response.read(limit + 1)
    except HTTPError as error:
        # urlopen raises the response itself before the context manager starts.
        error.close()
        raise


def check_update(*, via_gh=False):
    """Compare stable releases only on explicit request, without loading the exchange."""
    from http.client import HTTPException
    import json
    import re
    import subprocess
    import sys

    limit = 1024 * 1024
    try:
        data = release_data(via_gh, limit)
        if len(data) > limit:
            raise ValueError
        release = json.loads(data, parse_int=str)
        if (not isinstance(release, dict) or release.get("draft") is not False
                or release.get("prerelease") is not False):
            raise ValueError
        tag = release.get("tag_name")
        if (not isinstance(tag, str) or len(tag) > 255
                or not re.fullmatch(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", tag)):
            raise ValueError
        latest = tag[1:]
        remote = tuple(map(int, latest.split(".")))
    except (HTTPException, OSError, ValueError, RecursionError, subprocess.SubprocessError):
        print(f"UPDATE_UNKNOWN\tinstalled={VERSION}\tCould not verify the latest GitHub release.", file=sys.stderr)
        return 1
    local = tuple(map(int, VERSION.split(".")))
    result = "UPDATE_AVAILABLE" if remote > local else "AHEAD" if remote < local else "CURRENT"
    print(result, f"installed={VERSION}", f"latest={latest}", sep="\t")
    return 0
