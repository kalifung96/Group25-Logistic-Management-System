# Group 25 - Logistics Management System (Smart Delivery)

HKMU COMP3500SEF coursework prototype. This repository contains the Python web service, browser frontend, SQLite schema, tests, a synthetic-data machine-learning ETA model, and a demonstration route-order optimizer.

> **Coursework prototype, not a public production service.** No live GPS, real road routing, traffic feeds, commercial accounts, or verified real-world ETA accuracy. Run on your own computer only. The demo usernames and passwords below are **not** real user credentials.

## Requirements

- Python **3.11 or newer** (3.12 is a suitable choice)
- Windows, macOS or Linux; a browser such as Chrome/Edge
- Internet access only for installing packages (not required to run after installation)

## Install and run (macOS / Linux, including VS Code Terminal)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ai.txt
python app.py --port 8000
```

Go to **http://127.0.0.1:8000** on **the same computer**. Keep the Terminal running. Press `Ctrl+C` to stop the server. If the address is in use, use `--port 8001` and open port 8001.

## Install and run (Windows PowerShell / VS Code Terminal)

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.venv\Scripts\python.exe app.py --port 8000
```

Using `.venv\Scripts\python.exe` avoids PowerShell's script-execution-policy issue. Go to **http://127.0.0.1:8000** in your browser.

## Demo accounts (fictional data only)

| Role | Username | Password |
| --- | --- | --- |
| Customer | `alice` or `bob` | `DemoPass123!` |
| Dispatcher | `dispatch` | `DemoPass123!` |
| Courier | `courier` or `courier2` | `DemoPass123!` |

Credentials are deliberately public *demo* credentials. Do not use them outside this local project.

## Walkthrough

1. Sign in as `alice`, select an available product, and create an order with a fictional address and demo delivery zone. The system allocates stock in the same database transaction as creating the order.
2. Sign in as `dispatch`, assign the order to `courier`, and enter planned distance (km), weight (kg), and service type.
3. Sign in as `courier`, select the assigned shipment, change status to `in_transit`, and add a note.
4. Use **View AI delivery estimate** once the first in-transit event exists. The display shows **total estimated minutes since first in transit**, not minutes remaining. The API's numeric model output is in hours; the webpage converts it to minutes.
5. To demonstrate route suggestions, first assign **two or more active shipments to the same courier** in different zones. On the dispatcher's page choose courier and depot, then **Suggest optimized delivery order**. This is a zone-centroid straight-line heuristic (nearest neighbour plus 2-opt), not live navigation.
6. As the courier, demonstrate `in_transit` -> `exception` -> `in_transit` -> `delivered` with fictional recipient acknowledgement. The customer's order becomes completed and tracking events remain in history.
7. As `bob`, confirm another customer's order data is not visible in the normal interface.

**Do not use real names, addresses or customer information in the demo.**

## Testing and model evaluation

Run these in a separate VS Code Terminal after package installation; do not confuse starting the website with running the tests.

macOS / Linux:

```bash
source .venv/bin/activate
python verify.py
python -m ai_module.evaluate_model
```

Windows:

```powershell
.venv\Scripts\python.exe verify.py
.venv\Scripts\python.exe -m ai_module.evaluate_model
```

`verify.py` runs **40 Python service/unit tests** and **20 HTTP smoke checks** with an isolated test database. The two counts are different test types; they are not 60 independent acceptance scenarios. Historic results are recorded under `evidence/`, and should be rerun on the submitted computer.

The training pipeline uses 4,000 **synthetic** delivery records (3,200 training; 800 held-out testing). The previous hold-out evaluation gave MAE 0.169 hours for Gradient Boosting versus 0.754 hours for a training-median baseline (77.6% lower MAE). This **does not measure real-world delivery accuracy**.

If the website says **AI model unavailable**, verify your VS Code Terminal is using the environment with scikit-learn installed and that `artifacts/delivery_duration_model.joblib` exists. If necessary run:

```bash
python -m ai_module.train_model
```

`train_model` is **not required** every time you start the website if the included model artifact loads correctly.

## Source layout

- `app.py` - Python standard-library HTTP server, JSON API, validation, state transitions and data access (not FastAPI)
- `index.html`, `assets/` - browser UI and background image
- `schema.sql` - SQLite tables and keys
- `ai_module/`, `artifacts/`, `data/` - model training, prediction and synthetic data
- `tests/`, `verify.py` - automated test code and runner
- `docs/traceability-v3.csv` - requirement to implementation and test mapping
- `evidence/` - selected archived test output, not a substitute for re-running tests

## Important security and scope notes

- Local SQLite database files (`*.db`) and virtual environments (`.venv/`) **must not** be committed.
- Passwords use PBKDF2 and expiring opaque sessions. The API performs role checks. This is not JWT or a publicly secured production deployment.
- This repository does not include a live operational database. `app.py` initializes a local demo database at first run.
- Check the rights and attribution for bundled images before publishing the repository publicly. If the image is not cleared for publication, replace it with an authorised one and update the UI.
- No commercial production, real-time traffic or live route navigation claims are made.

## Course submission

In the group report (maximum 1,000 words, excluding source code), place the **real, accessible GitHub repository URL as the first line**. The final individual Microsoft Form also asks for that URL and the accessible 15-25 minute group recorded presentation URL. Do not paste a local `localhost` / `127.0.0.1` address.
