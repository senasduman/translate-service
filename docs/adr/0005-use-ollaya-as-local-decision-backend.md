# ADR-0005: Use Ollaya as the local translation decision backend

- Status: Accepted
- Date: 2026-09-26

## Context

TranslaGuard uses a generative model to produce translations. A separate
decision model can evaluate source text and source/translation pairs, returning
typed probabilities for classification, scoring, and binary judgments. It does
not generate the translation and cannot prove that a translation is correct.

The project is intended to be self-hosted, to avoid persisting translation
bodies, and to make its evaluation reproducible. Sending every translation to a
second hosted model would add another external data processor and availability
dependency.

Ollaya is an open-source daemon that runs open decision models locally. Its
native `/api/decide` endpoint accepts application state and typed questions and
returns probability distributions without producing free-form text.

Local inference still consumes memory, has model-download and cold-start costs,
and can return confident but incorrect answers. It is a risk signal, not a
safety proof.

## Decision

Use Ollaya as the only translation decision backend for the Decision Lab and
self-hosted installations.

1. Gemini remains the translation provider.
2. An application-owned `TranslationJudge` port evaluates source text and
   source/translation pairs.
3. An infrastructure adapter calls Ollaya's native `/api/decide` endpoint with
   `httpx`; no hosted decision SDK is used.
4. Deterministic application code converts typed answers and configurable
   thresholds into `accept`, `retry`, or `review` actions.
5. Tests use a fake Ollaya client and an HTTP mock. Live Ollaya tests are opt-in.
6. New installations start in `shadow` mode. Judgments cannot affect the public
   translation result until a labeled evaluation calibrates thresholds.
7. Ollaya runs out of process and is not embedded into the FastAPI application.
8. A model is pulled before readiness; API requests never trigger model pulls.

### Question contract

The first experiment uses two calls because translated text does not exist
during preflight.

Preflight questions classify the source domain, instruction-like content, and
the consequence of a material translation error. Postflight questions evaluate
meaning preservation, unsupported additions, material omissions, and tone.

These questions are hypotheses. They must be revised against labeled examples,
and multilingual behavior must be measured for every claimed language pair.

### Policy ownership

The model returns judgments; code owns policy. Thresholds remain experimental
until a labeled evaluation set supports them. Calibration is specific to the
answering model, question-contract version, and language pair.

### Evaluation and release gate

The lab compares baseline translation with the Ollaya-gated workflow on a
versioned set containing ordinary, ambiguous, high-stakes, multilingual, and
instruction-like inputs. It reports at least:

- false-accept and false-review rates by language pair and category;
- decision coverage at each threshold;
- Brier score or another proper scoring rule where binary labels exist;
- warm end-to-end latency, model cold-start time, and incremental decision time;
- input tokens and local CPU/GPU resource use;
- daemon errors and the selected behavior for each failure mode.

Only promote judgments into the normal translation path when the experiment
defines an acceptable operating point.

## Security and operations

- Set `OLLAYA_API_KEY` and pass the same secret to TranslaGuard as
  `DECISION_API_KEY`.
- Bind the development port to loopback. Never expose Ollaya directly to the
  public internet.
- Do not log decision request or response bodies.
- Record the backend, answering checkpoint, question-contract version, and
  latency as metadata without storing source or translated text.
- Treat model manifests and weights as untrusted inputs and retain digest
  verification.

## Consequences

- Self-hosted users do not send a second copy of translation content to a hosted
  decision provider.
- The application has no proprietary decision-model SDK or cloud decision API
  dependency.
- Deployments that enable Ollaya must budget for model storage, memory, warm-up,
  queueing, and health checks.
- The hosted portfolio demo may leave decisions disabled when its resource
  budget cannot support local inference.

## Alternatives considered

- Use a hosted decision provider: rejected because it adds another external
  processor, credential, quota, and runtime dependency.
- Embed ONNX inference into TranslaGuard: rejected because it couples model
  runtime and lifecycle concerns to the application service.
- Ask Gemini to translate and judge itself: useful as a benchmark, but
  correlated errors make it a weak sole gate.
