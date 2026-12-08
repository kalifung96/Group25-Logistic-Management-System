# How to upload this Group 25 repository to GitHub using VS Code

## 0. Final checks BEFORE making code public
- Open the unzipped `Group25-Logistics-Management-System` folder in VS Code (not the ZIP itself).
- Confirm you are uploading the actual agreed final code, not an older local copy. If your group has newer edits, replace the relevant source files in this clean folder first and rerun tests.
- Check `assets/` image rights, source code ownership/teammate consent, and that there are no real names, passwords, API keys, customer data, local databases or `.venv` folder staged.
- This pack already has `.gitignore`, but check `git status` before publishing. **Public repository = anyone can see the code.**

## 1. Make a new GitHub repository
1. Sign in at https://github.com/ (create a free account if needed).
2. Top-right **+** > **New repository** (or visit https://github.com/new).
3. Repository name, for example: `Group25-Logistics-Management-System`.
4. Set visibility to **Public** if the lecturer must access without an invitation; otherwise make it Private and ensure the lecturer can access it. Check with your group before publishing.
5. Do **not** initialise with a new README, license or .gitignore (this folder has a README/.gitignore already).
6. Click **Create repository**. Keep the resulting repository page open.

## 2. VS Code terminal (macOS / Windows)
With the project folder opened in VS Code, choose Terminal > New Terminal. Check files are visible (`ls` on Mac, `dir` on Windows). Run:

```bash
git init
git branch -M main
git add .
git status
git commit -m "Submit Group 25 logistics prototype and documentation"
```

If Git asks who you are, configure your own name and GitHub-linked email before committing:

```bash
git config --global user.name "Your actual GitHub name"
git config --global user.email "your-email@example.com"
```

Replace those examples with your own account information, then rerun `git commit`.

## 3. Link the local folder to GitHub and push
Copy the HTTPS repository URL from the newly created GitHub page. It looks like:

`https://github.com/YOUR_USERNAME/Group25-Logistics-Management-System.git`

**This is only a placeholder format, not a real repository URL.** Replace with your exact GitHub page URL:

```bash
git remote add origin https://github.com/YOUR_USERNAME/Group25-Logistics-Management-System.git
git push -u origin main
```

GitHub may ask you to sign in through your browser or Git Credential Manager. A regular GitHub password is **not** accepted as a Git command-line password. Follow the browser authorization flow or use a suitable personal access token if needed. Never paste a token in a screenshot or into ChatGPT.

If you see `remote origin already exists`, inspect with `git remote -v` and use `git remote set-url origin ACTUAL_REPO_URL` if the address is wrong.

## 4. Confirm the REAL link works
1. Open the repository URL in a private/incognito browser window **without signing in** if your repo is public.
2. Ensure `README.md`, `app.py`, `schema.sql`, `ai_module/`, `tests/` and `requirements-ai.txt` are visible.
3. Open README and check setup instructions and demo accounts.
4. Paste the verified URL into **the first line of the group's report** and **Question 8 of your individual Logbook Form**.
5. Save a screenshot of the repository page and the test commands/results for evidence.

## 5. To upload newer changes later

```bash
git add .
git commit -m "Update logistics system and documentation"
git push
```

Only commit changes you have reviewed. Avoid adding real customer data, `.db` files, `.venv/` or passwords/tokens.

## Alternative: GitHub website upload
For a small source folder, you can create a repository, choose **Add file > Upload files**, then drag the **contents of the unzipped project folder** (not the ZIP) into the browser, commit, and inspect the result. The VS Code + Git method is preferable because it keeps history and makes future updates easier.
