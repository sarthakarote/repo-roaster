# repo-roaster
# 🔥 GitHub Repo Roaster Pro

An AI-powered web application built with **FastAPI** and **Gemini 3.5 Flash Lite** that deep-scans any public GitHub repository and delivers brutally honest (or constructive) code reviews, 1v1 repo battles, auto-generated READMEs, and an interactive "Defend Your Code" chat.

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini_AI-4285F4?style=for-the-badge&logo=google&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)

---

## ✨ Features

* **Deep GitHub Scraper:** Automatically fetches repo metadata, language breakdown, recent commit messages, `README.md`, and dependency manifests (`package.json`, `pyproject.toml`, `requirements.txt`) via the GitHub REST API.
* **5 AI Personas:** Switch between **Brutal Senior Dev**, **Constructive Mentor**, **FAANG Recruiter**, **Tech Twitter Meme**, and **Paranoid Security Auditor**.
* **Interactive Analytics:** Visualizes 5 core metrics (*Code Quality, Docs, Commit Hygiene, Hireability, Architecture*) on a live **Chart.js Radar Chart**, plus a GitHub-style language bar and Commit Hall of Shame.
* **⚔️ 1v1 Repo Battle:** Pit two public repositories head-to-head and let the AI declare a winner with individual roasts.
* **✨ 1-Click Auto-README:** Generates a clean, recruiter-ready `README.md` for any scanned repo with one-click copy.
* **💬 Defend Your Code Chat:** Argue back with the AI in character or ask for specific refactoring advice.
* **✅ Interactive Checklist & History:** Check off refactoring tips in real time, save past roasts locally via `localStorage`, and export roasts as Markdown or share on X.
* **Fast & Resilient Backend:** Includes in-memory caching for repeated requests, live `/health` status monitoring, and automatic retry handling for API spikes.

---

## 🛠️ Tech Stack

* **Backend:** FastAPI, Python 3.12, `uv`, `httpx` (async HTTP), Pydantic v2, `google-genai` (`gemini-3.5-flash-lite`)
* **Frontend:** Single-file HTML5, Tailwind CSS (CDN), Chart.js, Canvas Confetti

---

## 🚀 Quick Start

### 1. Clone the repository
```bash
git clone [https://github.com/sarthakarote/repo-roaster.git](https://github.com/sarthakarote/repo-roaster.git)
cd repo-roaster
