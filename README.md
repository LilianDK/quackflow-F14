# quackflow-F14

PDF extraction with an on-premises LLM.

Web interface for uploading PDFs. A FastAPI microservice extracts the text, which is sent to an
on-premises LLM (OpenAI-compatible API, e.g. vLLM, Ollama, LM Studio) that reads out the variables defined in the
interface. The results appear as a table and can be exported as Excel.

```
Browser ──► app (FastAPI, :8765) ──► extractor (FastAPI, :8001)   PDF → text
                     │
                     └────────────► on-prem LLM  /v1/chat/completions   text → JSON with variables
                     └── Excel export (openpyxl)
```

## Getting started

You need Docker Desktop and a free Docker account: the base images are
[Docker Hardened Images](https://docs.docker.com/dhi/) from `dhi.io` and need a sign-in.

```bash
docker login dhi.io         # once, with your Docker ID
cp .env.example .env        # optional: preset LLM_BASE_URL and LLM_MODEL
docker compose up -d --build
```

Then open http://localhost:8765. The page shows at the top whether extractor and LLM are reachable.

The containers run without root rights. On Linux without Docker Desktop, set `APP_USER=<uid>:<gid>` in `.env` to the
owner of the project folder, otherwise the app cannot write to `data/`.

## Usage

1. **Define variables**: name, description (instruction to the LLM) and type (text, alphanumeric, number, date, yes/no).
   The definition applies to your own browser (see “Extraction profiles”).
2. **Upload PDFs**: by drag and drop, also several at once. They are processed one after the other.
3. **Check**: The PDF is shown on the right. The recognised values are highlighted in orange, and in the table these cells have an orange border.
4. **Export Excel**: sheet “Ergebnisse” (results, one row per PDF, item or combination) and sheet “Variablen” (the definition used).

## Languages

The interface is available in German and English. The button in the header shows the language you can switch to (“EN” or “DE”).
The browser remembers the choice; without one, the app starts in German. Switching keeps everything that has been typed.

- The switch covers the interface, the messages of the server and the release notes.
- Hints for variables and the descriptions and notes of profiles are translated in both directions, see below. Variable names,
  system prompts, names of profiles and extracted values stay as people or the documents wrote them. The Excel
  export keeps its German sheet names and headings.

German is the language in the code. The English texts are in `app/static/js/lang-en.js` (German text → English text), and
`app/static/js/lang.js` applies them to the page. Elements with `translate="no"` are never translated.
`app/tests/test_lang.py` fails if a text of the page or a message of the server has no English version.

### Translation of hints and descriptions

In these texts, German and English have equal rank. Whoever changes a text in one language makes it the source, and the connected LLM overwrites the other version in the background. A translation never starts another one.

- **Fields:** hints for variables, descriptions of profiles and notes of versions. Entries of fewer than three words are the same in both languages.
- **Not translated:** names of variables and profiles, because they are column headings and search terms, and the system prompt.
- **Extraction uses the original:** the app stores the wording someone wrote, and the LLM receives exactly this wording when it reads a document, whatever the language of the interface. The translation is only for display, so a tested profile version never changes.
- **Without a model:** the text is saved, both languages show the original, and the section says “Übersetzung ausstehend” (translation pending). The app tries again after every save and every 5 minutes. Texts from before this function count as German and are translated the same way.
- **Check:** an answer that is empty, far too long or short, or that has lost a number is rejected, and the translation stays pending until the next restart or change.
- **Lineage:** `data/translations.db` records source, translation, direction, time, model and prompt version of every translation, for profiles also the creator of the version. The page shows the list under “Übersetzungen” (translations), the API under `GET /api/variables/translations` and `GET /api/profiles/{id}/translations`. The server log contains direction, model and prompt version, but neither texts nor the ID of the browser.
- **API:** the header `X-Language: de` or `en` sets the language of these texts in requests and answers, without it German applies.

The rules and the prompt are in `app/bilingual.py`, the storage is in `app/bilingual_texts.py`, and `app/translations.py` connects both to variables and profiles.

## API

| Service   | Endpoint               | Purpose                                |
|-----------|------------------------|----------------------------------------|
| extractor | `POST /extract`        | PDF (multipart `file`) → text per page |
| extractor | `POST /highlight`      | PDF + passages → PDF with orange highlights |
| app       | `GET/PUT /api/variables` | read/save the definition of variables |
| app       | `GET/POST /api/profiles` | list profiles, save a new profile    |
| app       | `POST /api/profiles/new` | start afresh: empty variables, default prompt |
| app       | `POST /api/profiles/{id}/versions` | save the current settings as the next version |
| app       | `POST /api/profiles/{id}/versions/{n}/load` | load a version into your own settings |
| app       | `PUT /api/profiles/{id}/archived` | archive or restore a profile |
| app       | `POST /api/process`    | PDF → extractor → LLM → values         |
| app       | `POST /api/export`     | results → `.xlsx`                      |
| app       | `GET /api/health`      | reachability of extractor and LLM      |
| app       | `POST /api/unzip`      | ZIP → PDFs contained in it             |
| app       | `GET /api/release-notes?lang=de` or `en` | release notes in the given language |

Swagger documentation: http://localhost:8765/docs

## Notes

- Scanned PDFs without a text layer yield no text (no OCR included); they are marked as errors.
- Long documents are cut off after `LLM_MAX_CHARS` characters. Adjust the value to the context window of the model.
- If the LLM server does not support `response_format`, set `LLM_JSON_MODE=false`.

## Local development without Docker

```bash
pip install -r extractor/requirements.txt -r app/requirements.txt
(cd extractor && uvicorn main:app --port 8001) &
(cd app && DATA_DIR=../data LLM_BASE_URL=http://localhost:11434/v1 uvicorn main:app --port 8000 --reload)
```

## Method: AI or regex

Using the selection field “Method” in the interface:

- **Automatic** (default): first the AI; if it is not reachable or answers incorrectly, regex is used. The table then shows “Regex” and the reason.
- **AI**: only the AI.
- **No AI**: only regular expressions (regex), the AI is not asked.

A regular expression can be stored for every variable (not case-sensitive). If it contains a group in brackets,
only its content counts as the value, e.g. `Rechnungsnummer:\s*(\S+)`. Date variables without their own pattern take the first date in the
document, variables with “IBAN” in their name the first IBAN. Variables without a pattern stay empty in regex mode.

## Tables with several items

Under “Manage variables”, the column “Occurrence” defines how often a value appears in the document:

| Occurrence | Meaning | Example |
|---|---|---|
| once | one value per document, appears in every row | call-off number |
| multiple | several values per document, each applies to all items | project IDs |
| per item | separate value per table row | service category, quantity, unit price |

The results table and Excel contain one row per combination: two project IDs and three items result in six rows.
Amounts per item then appear several times, so a simple sum over the column would be too high. With regex, “multiple” takes
all different matches of the pattern (e.g. `P-\d+`), and “per item” assigns the nth match to the nth row.

The “Hint for the AI” for each variable and the system prompt explain to the AI what is meant (e.g. “net, not
gross” or “ignore total rows”). The app adds the answer format itself; it does not belong in the prompt.

## Extraction profiles

A profile contains variables and system prompt for one kind of PDF, plus customer, name, description, author, date and the
LLM it was tested with. The LLM is just information: if a different model is currently running, the app shows a notice.

- Profiles are visible to everyone. Every change creates the next version, and saved versions are never overwritten.
- Loading and editing only affects your own browser. The app has no sign-in: the interface generates a random
  identifier and sends it as the header `X-Workspace`. It separates settings and is no access protection. Anyone who deletes the
  browser data or changes browser starts with the initial values and loads their profile again.
- The initial values are the shared files `variables.json` and `system_prompt.txt`. API calls without `X-Workspace`
  read and change exactly these.

Storage in the data folder: `profiles.json` (all profiles) and `workspaces/<identifier>/` (settings per browser).

## Version number and release notes

The version number is in `app/VERSION` and is increased with every change. The release notes are in
`app/RELEASE_NOTES.md` (German) and `app/RELEASE_NOTES.en.md` (English): newest version at the top, `### <version>` as the heading,
bullet points with `- `. Both files get an entry for every version. They appear in the app when you click the info icon next to the version number.

## Tracing with Langfuse

Every processing run creates a trace `process-pdf` in Langfuse with two steps:

- `pdf-extract`: call to the extractor (pages, number of characters, errors)
- `llm-extract-variables`: the LLM call as a generation, with model, prompt, answer, token usage and duration

To switch it on, set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in `.env` (self-hosted
Langfuse version 3 or later). Without keys, tracing is off and the app runs unchanged. With `LANGFUSE_LOG_CONTENT=false`
no document contents are transferred, only metadata. The status box in the interface shows whether tracing is active.

## Connecting a local LLM

The app talks to any server that offers the OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`),
e.g. Ollama, LM Studio, vLLM or llama.cpp. This is set exclusively through `.env` or environment variables
(`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_JSON_MODE`, `LLM_VERIFY_TLS`), in the cluster through the Helm values `llm.*`.
The status box at the top shows whether server and model are reachable.

| Where does the model run? | Address |
| --- | --- |
| Ollama on the same computer | `http://host.docker.internal:11434/v1` |
| LM Studio on the same computer | `http://host.docker.internal:1234/v1` |
| Ollama as a container in this project | `http://ollama:11434/v1` (see below) |
| Server in the internal network | e.g. `https://llm.intern.example/v1` |

Start Ollama as a container alongside the app:

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull gemma4
```

This container (hardened image) only uses the CPU. With a graphics card, start Ollama directly on the computer and connect it as
above. Anyone who used it before version 1.16.1 has to load the model again once; the old volume
`quackflow-f14_ollama` can then be removed.

**Ollama and long documents:** By default Ollama works with a small context window (2048 to 4096 tokens depending on the version)
and shortens longer prompts without an error message. The AI then hardly finds any values. Remedy: start Ollama with a larger context,
e.g. `OLLAMA_CONTEXT_LENGTH=16384`, or reduce `LLM_MAX_CHARS`. The app shows a note in the status column when it detects shortening.

**Self-signed or internal certificate:** If the app reports that the certificate of the AI server is not trusted, set
`LLM_VERIFY_TLS=false` in `.env` as with firefly-ARC, or in the cluster as a parameter in the Argo CD manifest:

```yaml
helm:
  parameters:
    - name: llm.verifyTls   # only for self-signed certificates in your own network
      value: "false"
```

The connection stays encrypted, but the app then no longer checks whether it is really your own AI server that answers.

## Docker Hub

Finished images: `<user>/quackflow-f14-app` and `<user>/quackflow-f14-extractor`.

**Automatically through GitHub Actions** (`.github/workflows/docker-hub.yml`): in the GitHub repository, create the secrets
`DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` once under *Settings > Secrets and variables > Actions*
(Docker Hub > Account Settings > Personal access tokens, permission “Read & Write”).
After that, the tag `latest` is uploaded on every push to `main`, and with a Git tag such as `v1.1.0` also `1.1.0`.
For pull requests the images are only built and checked.

The same token also signs in to `dhi.io`. Before the upload, the workflow starts both images with the
security settings of the cluster and processes a sample PDF (`tools/image_test.sh`, which also runs locally).

**By hand:**

```bash
docker login
docker login dhi.io
DOCKERHUB_USER=<user> docker compose build
DOCKERHUB_USER=<user> docker compose push app extractor
```

**Start with the finished images** (without building them yourself):

```bash
DOCKERHUB_USER=<user> docker compose -f docker-compose.yml -f docker-compose.hub.yml up -d
```

## Kubernetes with Helm and Argo CD

The chart is in [`charts/quackflowf14`](charts/quackflowf14), structured as in app-portal.

```
 push ──▶ GitHub (LilianDK/quackflow-F14)
            │
            ├─ docker-hub.yml: build images ──▶ Docker Hub  <user>/quackflow-f14-app|extractor:sha-xxxxxxx
            │                  └─ writes image names and tag into charts/quackflowf14/values-prod.yaml (commit)
            │
            ├─ chart.yml: helm lint/template with values-prod.yaml
            │
            └─ charts/quackflowf14  +  values-prod.yaml
                  ▲
                  └── Argo CD syncs ──▶ namespace quackflowf14:
                         HTTPRoute (platform) ─▶ service ─▶ deployment app ─▶ service ─▶ deployment extractor
                                                                 └─ PVC data (profiles, settings)
```

* **Values for the cluster** are in [`values-prod.yaml`](charts/quackflowf14/values-prod.yaml), above all
  `llm.baseUrl` and `llm.model`.
* **Image tag:** set automatically by the workflow after every build on `main`. Rollback = Git revert.
* **Data storage:** one PVC (`persistence.*`), therefore the app runs with exactly one pod. The PVC is kept when the app is deleted.
* **Security:** containers run without root rights and with a read-only file system (only `/data` and `/tmp` are writable).
  The images are hardened: no shell, no package manager. `kubectl exec … sh` therefore does not work, use `kubectl debug` instead.
* **Access from outside:** as with app-portal, through the HTTPRoute of the platform to the service `quackflowf14` (port 80).

### Setup in Argo CD (UI)

| Field | Value |
|---|---|
| Application Name | `quackflowf14` |
| Project | `default` (or your project) |
| Sync Policy | Automatic, Prune Resources, Self Heal |
| Sync Options | Auto-Create Namespace |
| Repository URL | `https://github.com/LilianDK/quackflow-F14.git` |
| Revision | `main` |
| Path | `charts/quackflowf14` |
| Cluster URL | `https://kubernetes.default.svc` |
| Namespace | `quackflowf14` |
| Helm → Values Files | `values-prod.yaml` |

[`argocd/application.yaml`](argocd/application.yaml) is the same as YAML.

### Secret values (optional)

API keys for the AI and Langfuse keys do not belong in the public repository. If needed, create them before the first sync:

```powershell
kubectl create namespace quackflowf14
kubectl -n quackflowf14 create secret generic quackflowf14-secrets --from-literal=LLM_API_KEY=... --from-literal=LANGFUSE_PUBLIC_KEY=... --from-literal=LANGFUSE_SECRET_KEY=...
```

If the secret is missing, the app still starts, just without these values. If the Docker Hub images are private, also create a pull secret and enter it under `imagePullSecrets`.

### Checking locally

```bash
helm lint charts/quackflowf14 -f charts/quackflowf14/values-prod.yaml --strict
helm template quackflowf14 charts/quackflowf14 -f charts/quackflowf14/values-prod.yaml
```

## Adjusting the look

All settings for the look are in **`app/static/css/theme.css`**. The other CSS files only use these variables, so you do not have to touch them.

| What | Variable in `theme.css` |
| --- | --- |
| Typeface | `--font-sans`, `--font-mono` |
| Overall font size | `--font-size-root` (all other sizes scale with it) |
| Individual font sizes | `--text-xs` … `--text-h1`, `--text-lead`, `--text-brand` |
| Spacing | `--space-1` … `--space-7`, `--page-padding-x`, `--panel-gap`, `--panel-padding-x/y` |
| Corners and shadows | `--radius-sm`, `--radius-md`, `--panel-shadow` |
| Width of the PDF view | `--viewer-width` |
| Light / dark colours | sections 5 and 6 (`--primary`, `--text`, `--muted`, `--panel` …) |
| Duck parade (waiting animation) | `--duck-…` (ducks), `--flag…` (flag) |
| Background pattern | `--pattern`, `--veil` (dimming), `--pattern-size` |

After a change, run `docker compose up -d --build` and reload the page. For local development without Docker, reloading is enough.

## Structure of the code

```
app/                      main API and interface
  main.py                 API endpoints
  pipeline.py             process one PDF: text -> AI or regex -> highlighting
  llm/prompts.py          what goes to the AI (system prompt, task, answer schema)
  llm/answer.py           what comes back (extract JSON, assign values to the variables)
  llm/api_key.py          clean the API key, hints when access is denied
  llm/client.py           HTTP calls to the AI, connection test, error texts
  regex_extract.py        extraction without AI
  value_types.py          variable types and conversion of the values
  archive.py              get PDFs from ZIP archives
  extractor_client.py     calls to the extractor
  storage.py              store variables and system prompt per browser, AI connection from .env
  profiles.py             profiles with customer and versions
  models.py               data models of the API
  excel.py                Excel export
  tracing.py              optional Langfuse tracing
  VERSION, RELEASE_NOTES.md, RELEASE_NOTES.en.md  version number and release notes (info icon in the header)
  tests/                  tests (AI and extractor are simulated)
  static/
    index.html            page structure
    css/theme.css         design settings
    css/base.css          font, buttons, input fields
    css/layout.css        header, columns, boxes, phone view
    css/parade.css        duck parade: waiting animation during an AI run
    css/components.css    individual areas (variables, upload, table, PDF view)
    css/profiles.css      extraction profiles
    js/main.js            entry point, loads the other modules
    js/lang.js, lang-en.js  language button and English texts
    js/*.js               one module per area (variables, prompt, upload, results, viewer …)
extractor/                microservice: read PDF text and highlight passages
  main.py                 API endpoints (/extract, /highlight)
  highlight.py            find passages and highlight them in orange
  tests/                  tests with generated sample PDFs
tools/mock_llm.py         fake AI server for local tests without a model
tools/image_test.sh       build Docker images, start them as in the cluster and process a PDF
charts/quackflowf14/     Helm chart for Kubernetes (Argo CD: argocd/application.yaml)
```

## Licence

MIT, see [LICENSE](LICENSE).
