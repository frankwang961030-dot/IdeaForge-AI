# IdeaForge AI

**Who spotted the risk, who fixed it and what still needs testing?** IdeaForge AI helps a team answer those questions after a long discussion. It links a proposal to the original comments, keeps each score open to review and records simulated funding talks separately.

[Installation and tests](INSTALL.md) · [System diagram](architecture.svg) · [AI disclosure](AI-DISCLOSURE.md)

## Try it locally

On Windows with Python 3.12, open **Start.cmd** in the application root. First use may download dependencies. Open [IdeaForge on this computer](http://127.0.0.1:8765/) and choose **Sign in**. The launcher creates fictional accounts with unique passwords in `local/demo.json`. Keep that file private. For an explicitly offline session, use the [manual setup](INSTALL.md) in a new copy.

1. **Mira · creator** — Open **ShadeRoute**, then its proposal. Follow the risk citation back to Noa’s concern about tracking children. Look for Sol’s adopted suggestion to keep routes on the device.
2. **Mira · creator** — Revise the idea to include an offline trial, save and generate a new proposal. Compare the versions. Export one as HTML for reading or JSON for further analysis.
3. **Sol · collaborator** — Inspect the contribution calculation and appeal a score. Sign back in as Mira to record a reasoned review. Use **Admin** to respond to the appeal.
4. **Vale · investor** — Offer simulated terms on the public project. As Mira, counter. As Vale, respond. Sign in as **Noa** to check that a third party cannot read the terms.

Sign out between roles or use separate browser profiles. English and Traditional Chinese are available. Quotes retain the original wording.

The film’s **Loop Library** scenario is a new project created during the walkthrough. To reproduce it, publish a six-week pilot lending 12 refurbished laptops as Mira. Support the pilot as Sol, raise the risk of stored borrower histories as Noa and propose one-time loan codes with a test of 20 offline returns as Sol. Adopt the change as Mira, revise the plan to delete codes on return and generate. These are fictional plans. No student trial took place.

## How a decision stays traceable

![Browser and FastAPI use local scoring and SQLite. Optional providers return advice for validation.](architecture.svg)

| Follow the record | What to inspect |
| --- | --- |
| Discussion → proposal | ForgeExtract 2 selects excerpts for nine sections and flags gaps. A V reference identifies a saved version. A C reference identifies a comment. The source digest helps detect changes to the text. |
| Evidence → score | ForgeScore 2 uses the strongest eligible item per dimension. Default weights are 30% originality, 30% impact, 20% technical feasibility, 15% constructive criticism and 5% participation. A support vote alone earns zero. |
| Score → review | A separate model assessment can retain or reduce eligible points. The stored rule score survives. A human reviewer can record a different assessment and explain it. Changed weights apply to future generations. |
| Offer → decision | The two parties can inspect dated negotiation events. Offers remain separate from proposal inputs. All funding is simulated. Scores and shares grant no equity, payments or rights. |

## What runs where

- `static/` contains the responsive browser interface. `app.py` handles sessions, permissions, source checks and database transactions. `seed.py` supplies fictional examples.
- `engine.py` implements deterministic extraction and scoring. The offline mode needs no model or API key. Optional Ollama can propose next actions using a configured local model.
- `cloud.py` handles optional DeepSeek Flash requests. A public project and explicit owner consent for that generation are required. Selected excerpts may contain identifying information. Use fictional content only. Check the provider label on each result.
- `tests/`, `journey.py` and `journey2.py` cover API, engine and browser behavior. The Windows rerun at revision `8d1992a` passed 91 pytest cases with one test-client deprecation warning and 23 Chrome scenarios. Mobile checks used emulation. These runs do not measure live model quality.

## Scope and provenance

Keep this prototype on loopback. Review exports before sharing because they include source excerpts. A citation can show who said something. A reviewer still needs evidence that the claim is true. Keyword rules may overlook useful work, and generated text can misinterpret a quote.

The owner supplied requirements and authorized access. Codex agents performed most engineering and test work, along with design, review and media preparation. See the [full disclosure](AI-DISCLOSURE.md).

## Reproducibility and scope

This is a clean source snapshot of private development revision 8d1992a. Product and test files are byte-identical to that build. The public history starts with the export. Local databases, operator reports, recordings, generated credentials, voice assets and external dependencies are excluded. See [dependency inventory](DEPENDENCIES.md) and [AI limitations](AI-DISCLOSURE.md#limits-observed-in-the-recorded-example).

The filmed example uses one DeepSeek request. No key or payment is required for the offline demonstration. No cloud provider credential accompanies this release. Keep the service on localhost.

## License

Copyright (c) 2026 frankwang961030-dot. The project source code and accompanying project documentation in this repository are available under the [MIT License](LICENSE). This grant excludes separately distributed video, narration, voice packs, models, external services and third-party dependencies. Their respective terms apply.
