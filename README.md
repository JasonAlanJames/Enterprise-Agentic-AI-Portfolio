# Enterprise Agentic AI | AI Solutions Engineering Portfolio

**Jason James - Software Engineer / AI Solutions Engineer**

A local, offline adaptation of an enterprise customer support AI platform. Demonstrates original engineering components with synthetic policies and isolated provider adapters. No cloud account or API key is required.

## Run locally

Requires Python 3.10+; no third-party packages required.

```sh
python -B -m unittest discover -v
python server.py
```

Open http://127.0.0.1:8768. Try refund, cancellation and support requests. Stop with Ctrl+C.

## Architecture

```mermaid
flowchart TD
    A[Local browser] --> B[Loopback HTTP service]
    B --> C[Offline orchestration engine]
    C --> D[Heading-aware chunking and local vector retrieval]
    C --> E[Conversation context]
    C --> F[Guarded tool gateway]
    C --> G[Trace safety and cost estimation]
    C --> H[Voice policy coordination]
```

## Engineering scope

Original modules demonstrate bounded context, evidence retrieval, authorization, replay rejection, trace filtering, pricing calculations and speech coordination. The portfolio uses synthetic data, deterministic vectors and simulated provider behavior. It does not invoke an LLM, synthesize live audio, execute financial transactions or reproduce the production deployment.

See [source provenance](PROVENANCE.md) and [security boundaries](SECURITY.md).

