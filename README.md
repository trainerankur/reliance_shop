# Reliance Digital – Store Operations Portal

A small starter repository for the Reliance Digital case study. It provides a product catalogue and inventory view that can be extended by a development team using an AI coding assistant.

## Technology stack

- Backend: Python 3.11+, FastAPI
- Database: MySQL 8.4
- Frontend: React 18, Vite, JavaScript
- Tests: pytest

## Repository layout

```text
reliance-digital-store-portal/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── models.py
│   │   └── services/
│   │       └── product_service.py
│   ├── tests/
│   │   └── test_products.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   └── main.jsx
│   ├── index.html
│   └── package.json
├── database/
│   ├── generate_setup_sql.py
│   └── setup.sql
├── input/
└── README.md
```

## Setup

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Frontend

In a separate terminal:

```powershell
cd frontend
npm install
```

## Run locally

Start the backend:

```powershell
cd backend
.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000
API docs: http://127.0.0.1:8000/docs

Start the frontend in a second terminal:

```powershell
cd frontend
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173).

The frontend calls `http://127.0.0.1:8000` directly and expects the backend CORS origin `http://localhost:5173`.

## API endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check |
| `GET` | `/api/products` | List active products; optional `search` query |
| `GET` | `/api/products/{product_id}` | Get a product by ID |
| `GET` | `/api/products/low-stock` | List low-stock products; optional `threshold` query (default `5`) |
| `PATCH` | `/api/products/{product_id}/stock` | Update stock quantity |
| `POST` | `/api/auth/login` | Exchange configured username and password for a bearer token |

### Backend authentication

All `/api/products` endpoints require an
`Authorization: Bearer <access_token>` header. Submit JSON
`{"username":"...","password":"..."}` to `POST /api/auth/login`. A successful
login returns `access_token`, `token_type: "bearer"`, and `expires_in: 1800`.
Invalid credentials receive a generic `401`; missing, malformed, or expired
tokens receive `401` with `WWW-Authenticate: Bearer`. The API returns `503`
when required authentication settings are missing or invalid. `/health` remains
public.

Configure `API_USERNAME`, `API_PASSWORD_HASH`, and `API_TOKEN_SECRET` in
`backend/.env` (the tracked `backend/.env.example` contains placeholders). The
password hash format is
`pbkdf2_sha256$<iterations>$<base64-salt>$<base64-sha256-digest>`. Generate a
hash with Python's standard library and an interactive password prompt:

```powershell
python -c "import base64, getpass, hashlib, secrets; password=getpass.getpass('Password: '); salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 600000); print('pbkdf2_sha256$600000$'+base64.b64encode(salt).decode()+'$'+base64.b64encode(digest).decode())"
```

Set the returned value as `API_PASSWORD_HASH`; do not store the plaintext
password. Generate a separate signing secret with
`python -c "import secrets; print(secrets.token_urlsafe(48))"` and store it as
`API_TOKEN_SECRET` (it must be at least 32 UTF-8 bytes). Keep `.env` and the
generated secret private. Tokens are signed JWTs using HMAC-SHA256, contain the
configured username as `sub`, and expire after 30 minutes.

## Tests

Run the backend test suite:

```powershell
cd backend
.venv\Scripts\Activate.ps1
python -m pytest
```

Run one test module or test:

```powershell
python -m pytest tests/test_products.py
python -m pytest tests/test_products.py::test_search_products
```

Create a frontend production build:

```powershell
cd frontend
npm run build
```

The frontend has no configured test runner or lint script.

## Automated pull-request review

The GitHub Agentic Workflow in
`.github/workflows/store-operations-code-review.md` uses the
`store-operations-reviewer` custom agent. It reviews same-repository pull
requests when opened, reopened, marked ready for review, and whenever new
commits are pushed to them.
It posts a comment-only review; it does not approve or block a pull request.
Creating a branch without opening a pull request does not start a review. The
first review runs when the pull request is opened.

The GitHub Agentic Workflow in
`.github/workflows/store-operations-documentation-audit.md` uses the
`store-operations-coordinator` agent to check the repository documentation
against the code after each push to `main`. It creates an issue only when it
finds verifiable documentation gaps; otherwise, the run records that no action
is needed.

Before the workflow can run, add an approved GitHub Copilot token as a repository
Actions secret named `COPILOT_GITHUB_TOKEN` (Settings → Secrets and variables →
Actions). Do not put the token in source control or share it in chat. To compile
or validate workflow changes locally, install the GitHub CLI and `gh-aw`, then
run:

```powershell
gh aw compile store-operations-code-review --strict
```

Commit the generated `.github/workflows/store-operations-code-review.lock.yml`
along with its Markdown source. Run `gh aw compile --strict` to compile and
validate all agentic workflows, including the documentation audit.

## MySQL database

MySQL stores the existing product catalogue and the workbook data listed in
`input/metadata.json`. The workbook files contain Fragile States Index data;
the existing `customer_<year>` table mappings are retained for compatibility.
The public repository does not include the workbook files or generated
`database/setup.sql`; provide authorized source workbooks under `input/` before
generating and running the setup script.
The FastAPI product endpoints read the `products` table and retain their
existing response behavior.

Install and configure MySQL Server 8.4 locally, then from the repository root
generate the setup script and run it using an administrator database account:

```powershell
python database\generate_setup_sql.py
cmd /c '"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" --user=root --password < database\setup.sql'
```

The generated `database/setup.sql` creates the database and six tables, then
inserts the four existing products and all mapped workbook rows. It does not
drop tables or update/delete existing rows; run it against a fresh database.
Regenerate it after changing a workbook or `input/metadata.json`.

Create `backend/.env` with a `DATABASE_URL` value. Use a dedicated application
MySQL account rather than the root account, and keep its password out of source
control. The product API needs `SELECT` and `UPDATE` privileges on only the
`reliance_store_operations.products` table to read products and update stock.
Do not grant write privileges to the MySQL MCP account. Start from the tracked
example:

```powershell
Copy-Item backend\.env.example backend\.env
```

The backend loads `backend/.env` locally. Do not commit that file. Then start
the API:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

### MySQL MCP server

The workspace `.mcp.json` is intentionally excluded from the public repository
because it contains local integration settings. Configure it locally to start
the upstream
[designcomputer/mysql_mcp_server](https://github.com/designcomputer/mysql_mcp_server)
package with `uvx`. It provides `execute_sql`, `get_schema_info`, and
`get_table_sample` tools. Install `uv` so `uvx` is available, then set
`MYSQL_HOST`, `MYSQL_USER`, and `MYSQL_PASSWORD` in the environment from which
VS Code is launched. `MYSQL_PORT` defaults to `3306`; the database is set to
`reliance_store_operations`. Credentials are referenced from the environment
and are not stored in `.mcp.json`.

The upstream `execute_sql` tool supports data-changing SQL as well as reads.
Use a separate dedicated MySQL MCP account with `SELECT` privileges only; do
not rely on the MCP tool as a substitute for database permissions. Ensure
MySQL is running and reload the MCP server in VS Code after setting the
environment variables. These `MYSQL_*` settings configure the read-only MCP
process; the FastAPI backend uses its separate application account configured
through `DATABASE_URL` in `backend/.env`.

Product routes return HTTP `503` if the database URL is missing or the database
cannot be reached. The workbook tables are loaded into MySQL but are not used by
the current product API.

### SharePoint MCP server

Configure a local `.mcp.json` to run the read-only SharePoint Online MCP server
at `backend/app/sharepoint_mcp_server.py`. The configuration is not included in
the public repository because it contains local integration settings. The
server calls Microsoft Graph with an Entra ID application using the
client-credentials flow. Create an app
registration, grant and admin-consent the required Microsoft Graph **application
permissions**, then set these values in `backend/.env`:

- `SHAREPOINT_TENANT_ID`
- `SHAREPOINT_CLIENT_ID`
- `SHAREPOINT_CLIENT_SECRET`

For broad tenant site search, the app needs `Sites.Read.All`. To restrict access
to a specific site, prefer `Sites.Selected` and grant the app read access to
that site; site search may then be limited. Do not put the client secret in
`.mcp.json` or source control. Install the backend requirements and create
`backend/.venv` before starting the server; reload the MCP server in VS Code
after configuring credentials. The SharePoint MCP server loads these settings
from `backend/.env`; that file is ignored by git. Start from
`backend/.env.example` if you need to recreate it.

Set `SHAREPOINT_SITE_URL` to a tenant discovery URL or a specific site URL such
as `https://<tenant>.sharepoint.com/sites/YourSite`. Use `search_sites` to find
other sites.

The configured MCP tools are:

| Tool | Purpose |
| --- | --- |
| `get_site` | Read details for the configured site |
| `search_sites` | Search SharePoint sites by name or keywords |
| `list_site_lists` | List a site's lists and libraries |
| `get_list_items` | Read list items and fields by site and list ID |
| `list_document_libraries` | List document libraries at a site |
| `list_drive_items` | List files and folders in a library folder |

These tools only read SharePoint data; they do not create, update, or delete
sites, lists, files, or items. List responses are capped by the requested
`limit` (maximum 500) and report whether Graph has another page.

## Architecture

- `backend/app/main.py` defines the FastAPI application, CORS policy, health check, and API routes.
- `backend/app/models.py` defines the Pydantic `Product` model and validation constraints.
- `backend/app/services/product_service.py` contains product filtering and database reads.
- `backend/app/database.py` creates the configured SQLAlchemy database engine.
- `backend/app/mysql_mcp_server.py` contains the project-local MCP implementation exercised by backend tests; workspace MCP uses the upstream server package.
- `backend/app/sharepoint_mcp_server.py` provides read-only SharePoint site, list, and document-library tools using Microsoft Graph.
- `frontend/src/App.jsx` provides the React catalogue UI and search/loading/error state.
- `frontend/src/api.js` is the frontend HTTP boundary.
- `database/generate_setup_sql.py` builds a MySQL setup script from the configured workbooks.

## Store operations agent team

Workspace agents in `.github/agents/` coordinate scoped project changes:

- `store-operations-coordinator.agent.md` assigns work, integrates results, runs regression checks, and summarizes delivery.
- `store-operations-backend.agent.md` handles FastAPI, validation, and database-service changes.
- `store-operations-frontend.agent.md` handles React and frontend API changes.
- `store-operations-test.agent.md` owns focused regression tests without weakening existing checks.
- `store-operations-reviewer.agent.md` performs a read-only review of integrated changes.

Use the coordinator for cross-layer features. It agrees shared API contracts before parallel work, avoids concurrent edits to the same files, and requires existing behavior to be regression-checked. The project-local MySQL MCP server remains read-only; application writes belong in the FastAPI backend and require appropriately scoped application database privileges.

## Current functionality

- Calculate sums, differences, products, and quotients in the portal's calculator
- List products
- Search products by name
- View a product by ID
- View low-stock products

## Input file metadata

`input/metadata.json` maps each Excel file in `input/` to its destination table.
For example, `fsi-2019.xlsx` maps to `customer_2019`. Add or update an entry
there when input workbooks change; table names use the `customer_<year>` format.

## MySQL workbook loading agent

The `mysql-excel-loader` custom agent is defined in
`.github/agents/mysql-excel-loader.agent.md`. It uses the
`data-governance-compliance` skill and the
`.github/instructions/mysql-ingestion-error-handling.instructions.md` instruction.
The agent loads only explicitly approved workbooks into existing mapped tables,
using insert-only transactions. It does not create tables or update, delete,
replace, or upsert records. A target schema, stable duplicate-check key, approved
database access, and confirmation to commit are required before a load.

## Case-study extension

The development team wants AI-assisted changes to follow consistent repository conventions, project-specific expectations, quality practices, and safe-change boundaries. Use this repository to inspect the existing application and establish a consistent approach before asking the coding assistant to implement a new feature.

Do not assume that every future project will use this technology stack. The practices you establish should be adaptable to other languages and frameworks.
