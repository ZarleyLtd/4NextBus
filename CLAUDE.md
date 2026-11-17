# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Alexa skill (Python 3.11, AWS Lambda + DynamoDB) that speaks the next Dublin buses due at a stop, using the NTA GTFS-Realtime API. Invocation name: **four next bus**. The same skill also answers LUAS, DART and local-train (Irish Rail Commuter) questions. Sibling repos 4NextDart, 4NextTram and 4NextLocalTrain share the same shape.

## Dev server / port

There is **no dev server and no port**. This is a Lambda skill. To exercise it locally, run the proof-of-concept scripts or the tests (below), or invoke the deployed Lambda with `tools/deploy.py test`.

## Commands (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env                         # fill in NTA_API_KEY (+ ALEXA_SKILL_ID, ALERT_EMAIL for deploys)

.\.venv\Scripts\python tools\poc_next_bus.py 184   # local next-bus lookup for stop code 184
                                                    # also poc_next_luas.py / poc_next_dart.py / poc_next_train.py
.\.venv\Scripts\python -m pytest -q                 # all tests
.\.venv\Scripts\python -m pytest tests\test_speech.py::test_name -q   # single test

python tools\build_voice_model.py               # regenerate named-mode slot values in the interaction model
python tools\deploy.py code --dev               # deploy code to the DEVELOPMENT Lambda only
python tools\deploy.py code                     # deploy code to live Lambda
python tools\deploy.py stack ...                # template.yaml changes
python tools\deploy.py all                      # first-time full stack + upload
python tools\deploy.py test --stop 184          # invoke deployed Lambda directly
python -m ingest.build_timetable                # full timetable load into DynamoDB (~50 min)
```

TLS: if pip fails with `CERTIFICATE_VERIFY_FAILED` (Avast/proxy intercepting), bootstrap with `--trusted-host pypi.org --trusted-host files.pythonhosted.org --upgrade pip truststore`. Local tools call `truststore.inject_into_ssl()`. Never use `verify=False`.

## Architecture

- `src/skill/app.py` — ask-sdk-core request handlers; `handler(event, context)` is the Lambda entry point. Bus intents: `NextBusIntent`, `SetFavouriteStopIntent`, `GetFavouriteStopIntent`.
- `src/skill/named.py` — handlers for the named-station modes (LUAS/DART/train): station + direction parsing and multi-turn pending actions.
- `src/skill/service.py` — application service holding per-container caches (stop-code map and calendar refreshed hourly).
- `src/modes/{luas,dart,train}/` — per-mode station catalogs and services; `src/modes/direction.py` shared direction handling.
- `src/common/` — shared logic: `gtfs_time` (Europe/Dublin time), `predictions` (merge timetable + realtime, choose what to speak), `speech` (wording), `realtime` (NTA fetch), `rt_cache`, `store`.
- `src/common/rt_cache.py` — enforces NTA's **max 1 realtime call per 60 s** across all Lambda containers via a DynamoDB lock item (`META/RTLOCK`); losers serve their cached feed (≤5 min old) or fall back to timetable times.
- `src/common/store.py` — single-table DynamoDB (`pk`/`sk`), low-level boto3 client for fast cold starts. Key layout is documented at the top of the file (`STOP#<id>/SCHED[#MODE]`, `META/*`, `USER#<id>/PROFILE[#MODE]`). Table is provisioned 25 RCU/WCU (free tier).
- `ingest/` — daily timetable build: DuckDB over the TFI GTFS zip → DynamoDB. Keeps yesterday + 4 days so a missed run doesn't empty the skill. Run daily by `.github/workflows/ingest.yml` (00:10 UTC).
- `skill-package/` — Alexa manifest (`skill.json`) and `interactionModels/custom/en-GB.json`.
- `template.yaml` — CloudFormation (DynamoDB, Lambda, role, SSM param, budget). Everything stays inside AWS Always Free; no S3, no Secrets Manager.

## Domain rules worth knowing

- Users say the printed pole number (`stop_code`, e.g. `184`); the feed uses `stop_id` (e.g. `8220DB000184`).
- Dialog is `SKILL_RESPONSE`: the Lambda elicits missing `stopNumber` itself via `ElicitSlotDirective`.
- Speech: every bus in the next 10 min, at least 3, at most ~8; "due" under one minute; "scheduled" when no realtime update.
- Each mode has its own favourite. Bare "set my favourite stop to 184" saves the **bus** favourite. "Local train" means Irish Rail Commuter (not DART/InterCity). LUAS also matched as Lewis/Louis/Lucas/loos.
- Sample utterances contain only the tail after the invocation — never put "Alexa, ask four next bus" into `samples`.
- The published skill keeps `en-US`/`en-AU`/`en-CA`/`en-IN` as copies of `en-GB`; paste the model into **every** locale, and keep slot names unique (`luasStation`, `dartStation`, `trainStation`) or the India model fails to build.
- Deploy new code to the dev Lambda (`--dev`); live `FourNextBus-Skill` stays unchanged until certification.
- README has the full intent/utterance list and the checklist for cloning this into a sibling skill.
