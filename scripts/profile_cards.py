"""Generate self-contained profile cards from the public GitHub REST API."""
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
import json
import re

OWNER = "MVS-source"
API = "https://api.github.com"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
PALETTE = ("#2DD4BF", "#58A6FF", "#D2A8FF", "#F2CC60", "#FF9B80", "#A5D6A7")
CORE = ("Python", "TypeScript", "JavaScript", "C++")


def request_json(path):
    if not path.startswith("/") or path.startswith("//"):
        raise ValueError("Invalid public API path")
    request = Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-card-generator",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    # No authentication, personal token, private repository access or cookies.
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def collect(fetch=request_json):
    public = []
    page = 1
    while True:
        batch = fetch("/users/" + quote(OWNER, safe="") + "/repos?" +
                      urlencode({"type": "owner", "per_page": 100, "page": page}))
        if not isinstance(batch, list):
            raise ValueError("Unexpected repository response")
        for repo in batch:
            if (repo.get("private") is False
                    and repo.get("owner", {}).get("login", "").casefold() == OWNER.casefold()
                    and repo.get("visibility", "public") == "public"):
                public.append(repo)
        if len(batch) < 100:
            break
        page += 1
        if page > 20:
            raise ValueError("Repository pagination limit exceeded")

    def count(query):
        data = fetch("/search/issues?" + urlencode({"q": query, "per_page": 1}))
        if data.get("incomplete_results") is not False:
            raise ValueError("Incomplete public search results")
        total = data.get("total_count")
        if type(total) is not int or total < 0:
            raise ValueError("Invalid public count")
        return total

    all_prs = count(f"author:{OWNER} is:pr is:public")
    merged = count(f"author:{OWNER} is:pr is:merged is:public")
    if merged > all_prs:
        raise ValueError("Inconsistent pull request counts")

    languages = Counter()
    for repo in public:
        if repo.get("fork") is not False:
            continue
        name = repo.get("name", "")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise ValueError("Invalid repository name")
        # Only known public, non-fork, personally owned repositories.
        data = fetch("/repos/" + quote(OWNER, safe="") + "/" + quote(name, safe="") + "/languages")
        if not isinstance(data, dict):
            raise ValueError("Invalid language response")
        for lang, size in data.items():
            if isinstance(lang, str) and type(size) is int and size > 0:
                languages[lang] += size
    return (len(public), all_prs, merged), languages


def svg(title, description, body, height):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="{height}" '
        f'viewBox="0 0 640 {height}" role="img" aria-labelledby="title description">'
        f'<title id="title">{escape(title)}</title>'
        f'<desc id="description">{escape(description)}</desc>'
        '<rect x="1" y="1" width="638" height="' + str(height - 2) +
        '" rx="14" fill="#0D1117" stroke="#30363D" stroke-width="2"/>'
        '<g font-family="Arial, Helvetica, sans-serif">'
        f'{body}</g></svg>\n'
    )


def text(x, y, value, size=22, color="#C9D1D9", anchor="start", weight="400"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{escape(str(value))}</text>')


def stats_card(metrics):
    labels = ("Public repos", "Public PRs", "Merged PRs")
    body = text(28, 38, "GitHub stats", 27, "#58A6FF", weight="700")
    body += text(28, 65, "Public GitHub data · repositories include forks", 17)
    for i, (label, number) in enumerate(zip(labels, metrics)):
        x = 120 + 200 * i
        body += text(x, 116, f"{number:,}", 37, "#F0F6FC", "middle", "700")
        body += text(x, 150, label, 22, "#2DD4BF", "middle")
        if i < 2:
            body += f'<path d="M {x+100} 83 V 158" stroke="#30363D" stroke-width="2"/>'
    return svg("GitHub stats", "; ".join(f"{n} {l}" for l, n in zip(labels, metrics)), body, 180)


def languages_card(languages):
    if not languages:
        body = text(28, 38, "Language focus", 27, "#58A6FF", weight="700")
        body += text(28, 65, "Core stack · no usage ranking", 18)
        for i, name in enumerate(CORE):
            x = 28 + i * 147
            body += f'<rect x="{x}" y="91" width="142" height="48" rx="8" fill="#161B22" stroke="#30363D"/>'
            body += f'<circle cx="{x+16}" cy="115" r="5" fill="{PALETTE[i]}"/>'
            body += text(x+80, 122, name, 19, "#F0F6FC", "middle", "700")
        return svg("Language focus", ", ".join(CORE) + "; no usage ranking", body, 162)

    total = sum(languages.values())
    top = sorted(languages.items(), key=lambda item: (-item[1], item[0]))[:5]
    remainder = total - sum(size for _, size in top)
    if remainder:
        top.append(("Other", remainder))
    body = text(28, 38, "Public repository languages", 27, "#58A6FF", weight="700")
    body += text(28, 66, "Code bytes · owned public non-fork repositories", 17)
    left = 28
    for i, (lang, amount) in enumerate(top):
        width = 584 * amount / total
        body += f'<rect x="{left:.3f}" y="88" width="{width:.3f}" height="15" rx="3" fill="{PALETTE[i]}"/>'
        left += width
        x = 28 + (i % 2) * 295
        y = 135 + (i // 2) * 32
        body += f'<circle cx="{x+6}" cy="{y-6}" r="5" fill="{PALETTE[i]}"/>'
        safe_name = lang if len(lang) <= 23 else lang[:20] + "…"
        body += text(x+19, y, safe_name, 18)
        body += text(x+275, y, f"{amount/total:.1%}", 18, "#F0F6FC", "end")
    return svg("Public repository languages", "; ".join(f"{lang}: {amount/total:.1%}" for lang, amount in top),
               body, 140 + 32 * ((len(top) + 1) // 2))


def main():
    numbers, languages = collect()
    outputs = {"github-stats.svg": stats_card(numbers), "languages.svg": languages_card(languages)}
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, content in outputs.items():
        path = ASSETS / name
        path.write_text(content, encoding="utf-8")
    print("Generated two public profile cards.")


if __name__ == "__main__":
    main()
