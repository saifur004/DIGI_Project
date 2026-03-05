import re
from typing import Dict, List
from urllib.parse import urlparse

import requests

URL_REGEX = re.compile(r"https?://[^\s\)\]\}]+")


def extract_urls(text: str) -> List[str]:
    if not text:
        return []
    urls = re.findall(URL_REGEX, text)
    seen = set()
    unique_urls = []
    for url in urls:
        if url not in seen:
            unique_urls.append(url)
            seen.add(url)
    return unique_urls


def check_url_status(url: str, timeout: int = 8) -> Dict[str, object]:
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        info = {
            "url": url,
            "final_url": resp.url,
            "status_code": resp.status_code,
            "ok": resp.ok,
            "content_type": resp.headers.get("Content-Type", ""),
            "issues": [],
        }
        if not resp.ok:
            info["issues"].append("broken_or_unreachable")
        if resp.url.startswith("http://"):
            info["issues"].append("insecure_http")
        return info
    except requests.RequestException as exc:
        return {
            "url": url,
            "final_url": None,
            "status_code": None,
            "ok": False,
            "content_type": None,
            "issues": ["connection_error"],
            "error": str(exc),
        }


def classify_resource(url: str, content_type: str) -> str:
    domain = (urlparse(url).hostname or "").lower()

    if domain.endswith(".gov") or ".gov." in domain:
        return "government_report"
    if domain.endswith(".edu") or ".ac." in domain:
        return "university_page"
    if any(
        keyword in domain
        for keyword in ["springer", "ieee", "elsevier", "tandfonline", "sciencedirect", "wiley", "sagepub"]
    ):
        return "publisher_site"
    if "researchgate" in domain or "academia.edu" in domain:
        return "academic_repository"
    if "wikipedia.org" in domain:
        return "wikipedia"
    if "medium.com" in domain or "blog" in domain:
        return "blog"
    if "youtube.com" in domain or "youtu.be" in domain:
        return "video_platform"
    if "pdf" in (content_type or "").lower():
        return "pdf_document"

    return "generic_website"


def quality_score(resource_type: str) -> float:
    scores = {
        "publisher_site": 1.0,
        "academic_repository": 0.9,
        "government_report": 0.9,
        "university_page": 0.8,
        "pdf_document": 0.7,
        "wikipedia": 0.5,
        "blog": 0.4,
        "video_platform": 0.4,
        "generic_website": 0.5,
    }
    return scores.get(resource_type, 0.5)


def analyze_references(text: str) -> Dict[str, object]:
    urls = extract_urls(text)
    results = []

    for url in urls:
        status_info = check_url_status(url)
        resource_type = classify_resource(url, status_info.get("content_type", ""))
        score = quality_score(resource_type)

        entry = {
            "url": url,
            "final_url": status_info.get("final_url"),
            "status_code": status_info.get("status_code"),
            "ok": status_info.get("ok"),
            "type": resource_type,
            "quality_score": score,
            "issues": list(status_info.get("issues", [])),
        }

        if score < 0.6:
            entry["issues"].append("weak_web_source")

        results.append(entry)

    summary = {
        "total_urls": len(urls),
        "broken_urls": len([r for r in results if not r["ok"]]),
        "low_quality": len([r for r in results if r["quality_score"] < 0.6]),
        "references": results,
    }

    return summary
