# Reporting Agent (#9)

Per-participant feedback report generation (Phase 11) for the AssessorFlow assessment platform.

## What It Does

After the Evaluator Agent grades a participant's submission (Phase 10), the Reporting Agent generates a feedback report containing:

1. **MCQ Feedback** — served from pre-generated `option_explanations` (ADR-44, zero LLM calls). Explains why the correct answer is right and why each distractor is wrong.

2. **Open-Ended Feedback** — one LLM call per question. Generates constructive feedback referencing the model answer and the participant's specific response.

3. **Topic Gap Analysis** — groups incorrect MCQ answers by topic and calls the LLM once to produce weak/strong topic lists with study recommendations.

4. **Overall Summary** — deterministic text assembly (zero LLM). Includes percentage score, MCQ performance, and topic strengths/weaknesses.

## Architecture

```
                    ┌─────────────────────────────────┐
                    │          DOMAIN LOGIC            │
                    │  report_generator.py (feedback)  │
                    │  topic_gap_analyzer.py (gaps)    │
                    │  service.py (pipeline + audit)   │
                    └──────┬──────────┬────────────────┘
                           │          │
                    ┌──────┴──┐  ┌────┴─────┐  ┌────────┐
                    │ LlmPort │  │AssessPort │  │EvtPort │
                    └──┬──┬───┘  └────┬─────┘  └───┬────┘
                       │  │           │            │
                  ┌────┘  └────┐   ┌──┴──┐    ┌────┴───┐
                  │OpenAI│Gemini│   │Stub │    │Pub/Sub │
                  │      │     │   │     │    │ Stub   │
                  └──────┴─────┘   └─────┘    └────────┘
```

## Data Flow (Phase 11)

```
Orchestrator ──Pub/Sub──→ Reporting Agent          [assessorflow.reporting.trigger]
  Reporting ──gRPC──→ Assessment Submission        [GetEvaluation — scores + per-question details]
  Reporting ──gRPC──→ Assessment Submission        [GetApprovedQuestions — model answers + option_explanations]
  MCQ: assemble feedback from option_explanations  (zero LLM)
  OE:  call LLM for constructive feedback          (one call per question)
  Topic Gap: group wrong MCQ by topic → LLM        (one call per participant)
  Overall Summary: deterministic text assembly     (zero LLM)
  Reporting ──gRPC──→ Assessment Submission        [CreateReport — persist report]
  Reporting ──Pub/Sub──→ Orchestrator              [assessorflow.reporting.complete]
  Reporting ──Pub/Sub──→ Decision Audit            [audit.decision, audit.token-usage]
```

## Quick Start

```bash
# Install
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run with stub (no external services)
LLM_PROVIDER=stub uvicorn reporting_agent.main:app --port 8085

# Run with OpenAI
LLM_PROVIDER=openai LLM_MODEL=gpt-4.1-mini OPENAI_API_KEY=sk-... \
  uvicorn reporting_agent.main:app --port 8085

# Run tests
pytest tests/ -v
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `stub` | `stub`, `openai`, `gemini` |
| `LLM_MODEL` | `gpt-4.1-mini` | Model name |
| `OPENAI_API_KEY` | - | OpenAI key |
| `GOOGLE_AI_API_KEY` | - | Gemini key |
| `EVENT_ADAPTER` | `stub` | `stub`, `pubsub` |
| `ASSESSMENT_ADAPTER` | `stub` | `stub`, `postgres` |
| `PUBSUB_EMULATOR_HOST` | `localhost:18085` | Pub/Sub emulator |
| `PUBSUB_PROJECT_ID` | `assessorflow-local` | GCP project |

## API

### `POST /report`

```json
{
  "workflow_id": "WF-123",
  "assessment_id": "uuid",
  "participant_id": "uuid",
  "evaluation_id": "uuid"
}
```

### `GET /health`

Returns `{"status": "healthy", "service": "reporting-agent"}`.

## Pub/Sub Topics

| Topic | Direction | Description |
|-------|-----------|-------------|
| `assessorflow.reporting.trigger` | Subscribe | Receive report requests from Orchestrator |
| `assessorflow.reporting.complete` | Publish | Report generated |
| `assessorflow.audit.decision` | Publish | Decision audit (fire-and-forget) |
| `assessorflow.audit.token-usage` | Publish | Token usage tracking |

## Key Design Decisions

- **MCQ feedback = zero LLM** (ADR-44): Pre-generated `option_explanations` assembled deterministically
- **Topic gap = one LLM call**: Wrong MCQ grouped by topic before calling LLM
- **Overall summary = zero LLM**: Deterministic text from scores + topic analysis
- **Direct LLM calls**: OpenAI/Gemini SDK directly (no Model Broker)
- **Fire-and-forget audit**: Decision + token logging never blocks report generation

## Testing

```
18 tests, 0.5s

test_report_generator.py  — MCQ zero-LLM feedback, OE LLM feedback, is_correct derivation
test_topic_gap_analyzer.py — no MCQ → None, all correct → no LLM, wrong → LLM, fallback
test_service.py           — full pipeline, report write, Pub/Sub events, audit, token tracking
test_api.py               — HTTP endpoints
```

## Project Structure

```
src/reporting_agent/
├── main.py              # FastAPI + Pub/Sub subscriber
├── config.py            # Environment config
├── ports/               # LlmPort, AssessmentPort, EventPort
├── adapters/            # OpenAI, Gemini, Stub, Pub/Sub
├── domain/
│   ├── report_generator.py    # MCQ (ADR-44) + OE feedback
│   ├── topic_gap_analyzer.py  # MCQ wrong-answer aggregation
│   └── service.py             # Pipeline orchestration + audit
└── api/
    ├── routes.py        # POST /report, GET /health
    └── schemas.py       # Pydantic models
```
