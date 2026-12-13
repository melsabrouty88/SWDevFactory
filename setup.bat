@echo off
echo =============================================
echo  Starting Multi-Agent Software Factory Setup 
echo =============================================

:: 1. System Requirements Check
echo =============================================
echo  System Requirements Check
echo =============================================

:: Check for Antigravity CLI (agy)
where agy >nul 2>nul
if %errorlevel% neq 0 (
    echo [WARNING] Antigravity CLI ^(agy^) not found in PATH.
    echo This is required to natively run the LLM agents inside VS Code.
    echo Please ensure the Antigravity extension is installed and CLI is configured.
) else (
    echo [OK] Antigravity CLI ^(agy^) found.
)

:: Check for GitHub CLI (gh)
where gh >nul 2>nul
if %errorlevel% neq 0 (
    echo [WARNING] GitHub CLI ^(gh^) not found in PATH.
    echo This is recommended for managing GitHub authentication and PRs natively.
    echo Install instructions: https://cli.github.com/
) else (
    echo [OK] GitHub CLI ^(gh^) found.
)

echo.

:: 2. Create Python virtual environment if it doesn't exist
IF NOT EXIST venv (
    echo -^> Creating Python virtual environment (venv)...
    python -m venv venv
) ELSE (
    echo -^> Virtual environment already exists.
)

:: 2. Activate virtual environment
call venv\Scripts\activate.bat

:: 3. Upgrade pip
echo -^> Upgrading pip...
python -m pip install --upgrade pip

:: 4. Install main project dependencies
IF EXIST requirements.txt (
    echo -^> Installing main requirements...
    pip install -r requirements.txt
) ELSE (
    echo -^> No main requirements.txt found, skipping.
)

:: 5. Install dashboard specific dependencies
IF EXIST dashboard\requirements.txt (
    echo -^> Installing Dashboard UI requirements (Streamlit, Pandas)...
    pip install -r dashboard\requirements.txt
) ELSE (
    echo -^> No dashboard\requirements.txt found, skipping.
)

echo.
echo =============================================
echo  GitHub Personal Access Token (PAT) Setup
echo =============================================
echo To grant the orchestrator access to your repositories and PRs via MCP,
echo please complete the following GitHub authorization steps:
echo.
echo 1. Your default web browser will now open to the GitHub Token generation page.
echo 2. In the 'Note' field, enter a recognizable name (e.g., 'SWDevFactory-MCP').
echo 3. (Optional) Adjust the 'Expiration' drop-down to extend the token validity as needed.
echo 4. Under 'Select scopes', ensure the following checkboxes are selected:
echo    - [x] repo
echo    - [x] workflow
echo    - [x] read:user
echo    - [x] user:email
echo 5. Scroll to the bottom and click 'Generate token'.
echo 6. Copy your newly generated token.
echo 7. Recommended: Copy 'config\.env.example' to '.env' in the repository root and set GITHUB_PERSONAL_ACCESS_TOKEN.
echo 8. Or open 'config\mcp_servers.json' and replace the 'YOUR_GITHUB_PAT' placeholder with your copied token.

:: Open browser on Windows
start https://github.com/settings/tokens/new

echo.
echo =============================================
echo  Setup Complete! 
echo  After updating your PAT, double-click run.bat
echo =============================================
pause
