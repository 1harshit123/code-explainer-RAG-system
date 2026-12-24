import hashlib
from pipline.main import processing_repo

REPOS = [
    "https://github.com/python-world/python-mini-projects"
]

for url in REPOS:
    slug = f"repo_{hashlib.md5(url.encode()).hexdigest()}"
    assert processing_repo(url, slug), f"Seeding failed for {url}"