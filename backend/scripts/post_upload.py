"""Upload-endpoint tester (no curl needed).

Usage (inside the backend container):
  python scripts/post_upload.py <template> <action> <file>
  python scripts/post_upload.py history
Examples:
  python scripts/post_upload.py student-info validate sample_student_info.xlsx
  python scripts/post_upload.py student-info commit   sample_student_info.xlsx
  python scripts/post_upload.py illegal-stay commit   sample_illegal_stay.xlsx
  python scripts/post_upload.py history
Files are resolved relative to /app if not an absolute path.
"""
import json
import sys
import urllib.request as u
import uuid

BASE = "http://localhost:3030"


def _pretty(raw: bytes) -> str:
    try:
        return json.dumps(json.loads(raw.decode()), ensure_ascii=False, indent=2)
    except Exception:
        return raw.decode(errors="replace")


def post_file(template: str, action: str, path: str) -> None:
    if not path.startswith("/"):
        path = "/app/" + path
    data = open(path, "rb").read()
    boundary = "----b" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="upload.xlsx"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = u.Request(
        f"{BASE}/uploads/{template}/{action}",
        body,
        {"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        print(_pretty(u.urlopen(req).read()))
    except u.HTTPError as e:  # type: ignore[attr-defined]
        print("HTTP", e.code, _pretty(e.read()))


def get_history() -> None:
    print(_pretty(u.urlopen(f"{BASE}/uploads/history").read()))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "history":
        get_history()
    elif len(args) == 3:
        post_file(args[0], args[1], args[2])
    else:
        print(__doc__)
        sys.exit(1)
