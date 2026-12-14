import asyncio
import base64
import os
import re
from pathlib import Path
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from google import genai
from pydantic import BaseModel
load_dotenv()   
app = FastAPI(title="GitHub Repo Roaster Pro")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
INDEX_HTML = Path(__file__).resolve().parent / "src" / "index.html"

PERSONAS = {
    "brutal": "a ruthless, sarcastic senior staff engineer (Gordon Ramsay of code). Be hilarious, savage, and brutally honest.",
    "constructive": "a kind, supportive principal engineer mentoring a junior developer. Be encouraging and clear.",
    "recruiter": "a jaded FAANG technical recruiter deciding in 10 seconds whether to reject or interview this candidate.",
    "meme": "a chronically online Tech Twitter / Gen-Z developer using dev slang (skill issue, cooked, ship it, spaghetti, etc.).",
    "security": "a paranoid cybersecurity auditor who assumes every repo is one commit away from leaking production keys.",
}


# --- Request / Response Schemas ---
class RoastRequest(BaseModel):
    repo_url: str
    persona: str = "brutal"


class CategoryScores(BaseModel):
    code_quality: int
    documentation: int
    commit_hygiene: int
    hireability: int
    architecture: int


class AIRoastOutput(BaseModel):
    overall_score: int
    verdict_badge: str
    readme_grade: str
    roast: str
    commit_roast: str
    category_scores: CategoryScores
    strengths: list[str]
    red_flags: list[str]
    refactoring_tips: list[str]


class FullRoastResponse(AIRoastOutput):
    repo_name: str
    repo_url: str
    avatar_url: str
    stars: int
    forks: int
    open_issues: int
    languages: dict[str, float]
    recent_commits: list[str]
    raw_context: str


class BattleRequest(BaseModel):
    repo_url_1: str
    repo_url_2: str
    persona: str = "brutal"


class BattleResponse(BaseModel):
    winner: str
    repo1_name: str
    repo2_name: str
    repo1_score: int
    repo2_score: int
    summary: str
    repo1_diss: str
    repo2_diss: str
    why_winner_won: list[str]


class ChatRequest(BaseModel):
    repo_context: str
    persona: str = "brutal"
    history: list[dict[str, str]]
    message: str


class ReadmeRequest(BaseModel):
    repo_context: str


ROAST_CACHE: dict[tuple[str, str], FullRoastResponse] = {}


def _is_503_unavailable(exc: Exception) -> bool:
    code = getattr(exc, "code", None)
    status = getattr(exc, "status", None)
    if code == 503 or status == "UNAVAILABLE":
        return True
    msg = str(exc)
    return "503" in msg and "UNAVAILABLE" in msg


async def call_gemini(contents, config=None):
    """Call Gemini with 503 UNAVAILABLE retries and clean HTTP error handling."""
    kwargs: dict = {"model": "gemini-3.5-flash-lite", "contents": contents}
    if config is not None:
        kwargs["config"] = config

    max_retries = 3
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(**kwargs)
            if not getattr(response, "text", None):
                raise HTTPException(status_code=502, detail="Gemini API error: Empty response from Gemini.")
            return response
        except HTTPException:
            raise
        except Exception as exc:
            if _is_503_unavailable(exc):
                if attempt < max_retries:
                    await asyncio.sleep(2)
                    continue
                raise HTTPException(
                    status_code=503,
                    detail="Gemini is temporarily busy. Please try again in a few seconds.",
                ) from exc
            raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}") from exc


def parse_gemini_json(model_cls, text: str):
    """Validate structured JSON returned by Gemini or raise HTTP 502."""
    try:
        return model_cls.model_validate_json(text)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Invalid Gemini JSON response: {exc}") from exc


# --- GitHub Helpers ---
def parse_github_url(url: str) -> tuple[str, str]:
    match = re.search(r"github\.com/([^/]+)/([^/\s?#]+)", url.strip().rstrip("/"))
    if not match:
        raise HTTPException(status_code=400, detail="Invalid GitHub URL. Example: https://github.com/owner/repo")
    return match.group(1), match.group(2).removesuffix(".git")


async def fetch_repo_data(owner: str, repo: str) -> dict:
    headers = {"User-Agent": "repo-roaster-pro"}
    base = f"https://api.github.com/repos/{owner}/{repo}"

    async with httpx.AsyncClient(headers=headers, timeout=15.0) as http:
        meta_res = await http.get(base)
        if meta_res.status_code == 404:
            raise HTTPException(status_code=404, detail=f"Repo '{owner}/{repo}' not found or is private.")
        if meta_res.status_code == 403:
            raise HTTPException(status_code=429, detail="GitHub API rate limit hit (60 req/hr). Try again later.")
        meta = meta_res.json()

        # Fetch root files, languages, commits, and README
        contents_res = await http.get(f"{base}/contents")
        files = [f["name"] for f in contents_res.json()] if contents_res.status_code == 200 and isinstance(contents_res.json(), list) else []

        lang_res = await http.get(f"{base}/languages")
        lang_raw = lang_res.json() if lang_res.status_code == 200 else {}
        total_bytes = sum(lang_raw.values()) or 1
        languages = {k: round((v / total_bytes) * 100, 1) for k, v in list(lang_raw.items())[:6]}

        commits_res = await http.get(f"{base}/commits?per_page=8")
        commits = []
        if commits_res.status_code == 200 and isinstance(commits_res.json(), list):
            commits = [c["commit"]["message"].splitlines()[0][:90] for c in commits_res.json()]

        readme_res = await http.get(f"{base}/readme")
        readme_text = "No README found."
        if readme_res.status_code == 200:
            encoded = readme_res.json().get("content", "")
            readme_text = base64.b64decode(encoded).decode("utf-8", errors="ignore")[:3000]

        # Try fetching dependency manifest for deeper roasting
        manifest_text = ""
        for manifest in ["package.json", "pyproject.toml", "requirements.txt"]:
            if manifest in files:
                m_res = await http.get(f"{base}/contents/{manifest}")
                if m_res.status_code == 200 and "content" in m_res.json():
                    decoded = base64.b64decode(m_res.json()["content"]).decode("utf-8", errors="ignore")[:1200]
                    manifest_text = f"\n{manifest}:\n{decoded}"
                    break

    raw_context = (
        f"Repo: {owner}/{repo}\n"
        f"Description: {meta.get('description') or 'None'}\n"
        f"Topics: {', '.join(meta.get('topics', [])) or 'None'}\n"
        f"Stars: {meta.get('stargazers_count', 0)} | Forks: {meta.get('forks_count', 0)} | Open Issues: {meta.get('open_issues_count', 0)}\n"
        f"Languages (%): {languages}\n"
        f"Root Files: {', '.join(files[:35])}\n"
        f"Recent Commit Messages: {commits}\n"
        f"{manifest_text}\n"
        f"README Snippet:\n{readme_text}"
    )

    return {
        "repo_name": f"{owner}/{repo}",
        "repo_url": f"https://github.com/{owner}/{repo}",
        "avatar_url": meta.get("owner", {}).get("avatar_url", ""),
        "stars": meta.get("stargazers_count", 0),
        "forks": meta.get("forks_count", 0),
        "open_issues": meta.get("open_issues_count", 0),
        "languages": languages,
        "recent_commits": commits,
        "raw_context": raw_context,
    }


# --- Endpoints ---
@app.get("/")
async def serve_index():
    return FileResponse(INDEX_HTML)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.post("/api/roast", response_model=FullRoastResponse)
async def roast_repo(req: RoastRequest):
    owner, repo = parse_github_url(req.repo_url)
    persona_key = req.persona if req.persona in PERSONAS else "brutal"
    cache_key = (f"https://github.com/{owner.lower()}/{repo.lower()}", persona_key)
    if cache_key in ROAST_CACHE:
        return ROAST_CACHE[cache_key]

    data = await fetch_repo_data(owner, repo)
    persona_desc = PERSONAS[persona_key]

    prompt = (
        f"You are {persona_desc}\n"
        f"Analyze this GitHub repository and return a structured JSON review.\n"
        f"- overall_score: integer 1-10\n"
        f"- verdict_badge: short 2-3 word badge (e.g., 'Spaghetti Certified', 'FAANG Ready', 'Tutorial Clone', 'Hidden Gem')\n"
        f"- readme_grade: letter grade A+ to F\n"
        f"- roast: punchy 2-3 sentence review in character\n"
        f"- commit_roast: 1-2 sentences specifically roasting their recent commit messages\n"
        f"- category_scores: integers 1-10 for code_quality, documentation, commit_hygiene, hireability, architecture\n"
        f"- strengths: 3 specific bullet points\n"
        f"- red_flags: 3 specific bullet points\n"
        f"- refactoring_tips: 4 actionable technical improvements\n\n"
        f"Repository Data:\n{data['raw_context']}"
    )

    response = await call_gemini(
        prompt,
        config={"response_mime_type": "application/json", "response_schema": AIRoastOutput},
    )
    ai_out = parse_gemini_json(AIRoastOutput, response.text)

    result = FullRoastResponse(
        **ai_out.model_dump(),
        repo_name=data["repo_name"],
        repo_url=data["repo_url"],
        avatar_url=data["avatar_url"],
        stars=data["stars"],
        forks=data["forks"],
        open_issues=data["open_issues"],
        languages=data["languages"],
        recent_commits=data["recent_commits"],
        raw_context=data["raw_context"],
    )
    ROAST_CACHE[cache_key] = result
    return result


@app.post("/api/battle", response_model=BattleResponse)
async def battle_repos(req: BattleRequest):
    o1, r1 = parse_github_url(req.repo_url_1)
    o2, r2 = parse_github_url(req.repo_url_2)
    d1 = await fetch_repo_data(o1, r1)
    d2 = await fetch_repo_data(o2, r2)
    persona_desc = PERSONAS.get(req.persona, PERSONAS["brutal"])

    prompt = (
        f"You are {persona_desc}\n"
        f"Judge a 1v1 Repo Battle between Repo 1 ({d1['repo_name']}) and Repo 2 ({d2['repo_name']}).\n"
        f"Declare the exact winner repo name, give each a 1-10 score, write a punchy battle summary, "
        f"roast each repo individually, and list 3 reasons why the winner won.\n\n"
        f"--- REPO 1 ---\n{d1['raw_context']}\n\n--- REPO 2 ---\n{d2['raw_context']}"
    )

    response = await call_gemini(
        prompt,
        config={"response_mime_type": "application/json", "response_schema": BattleResponse},
    )
    return parse_gemini_json(BattleResponse, response.text)


@app.post("/api/chat")
async def defend_code(req: ChatRequest):
    persona_desc = PERSONAS.get(req.persona, PERSONAS["brutal"])
    history_text = "\n".join([f"{m['role'].upper()}: {m['text']}" for m in req.history[-6:]])

    prompt = (
        f"You are {persona_desc}\n"
        f"You just roasted this repository:\n{req.repo_context[:2500]}\n\n"
        f"Conversation so far:\n{history_text}\n"
        f"USER: {req.message}\n\n"
        f"Reply in character in 2-4 concise sentences. If they ask for a technical fix, give a real, helpful code/architecture tip while staying in character."
    )
    response = await call_gemini(prompt)
    return {"reply": response.text}


@app.post("/api/fix-readme")
async def generate_readme(req: ReadmeRequest):
    prompt = (
        f"Write a clean, professional, ready-to-paste GitHub README.md in Markdown for this repository. "
        f"Include badges, a punchy tagline, features, tech stack, setup instructions, and project structure.\n\n"
        f"{req.repo_context[:3000]}"
    )
    response = await call_gemini(prompt)
    return {"readme": response.text}