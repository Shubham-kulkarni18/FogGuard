# FogGuard Team Member Setup Guide (Windows)

Beginner-friendly setup and Git collaboration instructions for all four FogGuard team members on Windows PowerShell.

> **Current Status:** Phase 0 (`FG-001`–`FG-005`) and `FG-005A` collaboration setup are complete. Backend (`FG-006`–`FG-010`) and Frontend (`FG-027`–`FG-035`) application setup commands marked **Pending** must not be treated as already available.

---

## 1. Prerequisites

Install and verify these tools before cloning or starting work:

1. **Git for Windows:** Verify `git --version` works in PowerShell. Configure your identity once if not already set:
   ```powershell
   git config --global user.name "Your Name"
   git config --global user.email "your-email@example.com"
   ```
2. **Python (`3.11+`):** Required by existing audit scripts (`FogGuard-Data-Audit/README.md` specifies Python 3.11 or newer; Phase 1–4 audits ran on Python 3.13.5). Verify with `python --version`.
   - *Pending Backend Packages:* Exact FastAPI/backend dependency lock versions will be finalized in **`FG-007`**.
3. **Node.js (for Member 4 / Frontend integration):**
   - *Exact required Node.js and Next.js versions:* **Pending `FG-027`** (will be pinned when the Next.js workspace is initialized).
4. **Google Antigravity:** Ensure your local Antigravity environment has access to the cloned workspace directory and follows project documentation & safety rules.
5. **GitHub Collaborator Access:** Ensure your GitHub account has write access to `https://github.com/utkarshgupta-05/FogGuard.git`.
6. **Git Authentication on Windows:** Use HTTPS with Windows Git Credential Manager (`git credential-manager`) or SSH keys — never paste personal access tokens into code, logs, or chat.

---

## 2. Cloning the Repository & Tracking the Integration Branch

Run these commands in Windows PowerShell to clone the repository and start from the integration branch (`feature/fogguard-mvp`):

```powershell
git clone https://github.com/utkarshgupta-05/FogGuard.git
cd FogGuard
git fetch origin
git switch --track origin/feature/fogguard-mvp
git status
```

Confirm `git status` shows `On branch feature/fogguard-mvp` and `nothing to commit, working tree clean`.

---

## 3. Creating Your Individual Development Branch

Run **only your own branch command** while currently on the up-to-date `feature/fogguard-mvp` branch:

- **Member 1 (Backend, Data Foundation & Integration Lead):**
  ```powershell
  git switch -c feature/member-1-backend
  ```
- **Member 2 (AI/ML Prediction Engine):**
  ```powershell
  git switch -c feature/member-2-ml
  ```
- **Member 3 (Railway Routes, Historical Replay & Weather):**
  ```powershell
  git switch -c feature/member-3-route-weather
  ```
- **Member 4 (Frontend & User Experience):**
  ```powershell
  git switch -c feature/member-4-frontend
  ```

> **Important:** Always verify `git branch --show-current` equals `feature/fogguard-mvp` before running `git switch -c ...`, and never create another member's branch.

---

## 4. Daily Git Workflow (PowerShell)

1. **Check your branch and working tree before starting:**
   ```powershell
   git branch --show-current
   git status
   ```
2. **Synchronize your branch with the latest integration branch (`feature/fogguard-mvp`):**
   ```powershell
   git fetch origin
   git merge origin/feature/fogguard-mvp
   ```
   *(If merge conflicts arise, resolve them carefully in your editor, re-run tests, stage resolved files, and commit — never use `git reset --hard` or `git push --force`.)*
3. **Review and stage only intended changes (never secrets, `.venv`, or large datasets):**
   ```powershell
   git status
   git diff
   git add <specific-files-or-folders>
   git diff --cached --stat
   ```
4. **Commit using the project format (`<type>(<scope>): <description> [FG-XXX]`):**
   ```powershell
   git commit -m "docs: update member log for FG-XXX [FG-XXX]"
   ```
5. **Push to your own remote branch (`origin/feature/member-X-...`, NEVER `main` or `feature/fogguard-mvp`):**
   ```powershell
   git push -u origin <your-branch-name>
   git ls-remote origin refs/heads/<your-branch-name>
   ```
6. **Open a Pull Request on GitHub:**
   - Base branch: **`feature/fogguard-mvp`**
   - Compare branch: **`feature/member-X-...`**
   - Complete every section of `.github/PULL_REQUEST_TEMPLATE.md`, including actual test results and your updated personal log.
7. **Review and Merge:** The Integration Lead (Member 1) reviews the PR, checks contract compatibility and data-safety rules, and merges into `feature/fogguard-mvp`.

---

## 5. Project Setup Status by Component

### Existing Research & Audit Environment (Available Now)
Only the Phase 1–4 audit environment in `FogGuard-Data-Audit/` currently exists (`FogGuard-Data-Audit/requirements.txt` pins minimum audit packages: `pandas>=2.2.0`, `pyarrow>=15.0.0`, `numpy>=1.26.0`, `requests>=2.31.0`, `scikit-learn>=1.4.0`, `huggingface_hub>=0.23.0`, `scipy>=1.12.0`, `xgboost>=2.0.0`, `catboost>=1.2.0`):

```powershell
cd FogGuard-Data-Audit
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### MVP Application Setup (Pending Implementation)
- **Backend (`backend/`) — Member 1 (`FG-006` / `FG-007`):** **Pending.** Backend directory structure, `.venv`, FastAPI/Uvicorn versions, and startup scripts do not exist yet. Setup instructions will be added here once `FG-007` and `FG-008` are complete.
- **ML Module — Member 2 (`FG-011`–`FG-017`):** **Pending.** Will share or integrate cleanly with the Python backend environment established in `FG-007`.
- **Route & Weather Services — Member 3 (`FG-018`–`FG-026`):** **Pending.** Will integrate with the backend environment (`FG-007`) and local `FogGuard-Data-Audit/data_cache/` data paths.
- **Frontend (`frontend/`) — Member 4 (`FG-027`):** **Pending.** Next.js project initialization, `package.json`, Node version pin, and `npm`/`pnpm` dev commands do not exist yet.

---

## 6. Dataset Setup Warning

A fresh `git clone` contains the Phase 1–4 scripts, audit reports, JSON metadata summaries, comparison CSVs, and two small sample forecast snapshots, **but does NOT contain ~280 MB of excluded large raw and derived datasets** (`.gitignore` excludes `FogGuard-Data-Audit/data_cache/indian_railway_data/`, `rstgcn/`, `hf_delays/`, `india_geodata/`, `era5_grid/`, large `noaa_ghcnh/` files, `task3_causal_dataset.parquet`, `task4_multihorizon_dataset.parquet`, and `improved_joined_dataset.csv`).

Follow **`docs/DATA_SETUP.md`** to see which files are tracked in Git versus which files must be regenerated locally using `FogGuard-Data-Audit/scripts/`.
