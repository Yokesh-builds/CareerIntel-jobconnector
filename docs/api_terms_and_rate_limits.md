# Public API availability and operating limits

Reviewed 2026-12-12. This is a code-planning summary of public documentation, not a legal review or written vendor approval. No live production request was made as part of this review.

| Provider | Public job data reviewed | Limits / caveats found |
| --- | --- | --- |
| Greenhouse | [Job Board API](https://docs.greenhouse.io/job-board.html) documents public job listing endpoints; `content=true` includes job description content. Pay transparency ranges may require a separate per-job request. | Documentation warns requests may be rate-limited but the reviewed page does not establish a universal numeric quota for this connector. Extra compensation calls increase request volume. |
| Lever | [Postings API](https://github.com/lever/postings-api) exposes published postings from a company's public board and optional fields such as workplace type and salary. | The public endpoint covers published postings, not private ATS records. Application submission and private ATS APIs have separate authentication requirements and are not used here. No universal numeric public GET quota was confirmed in the reviewed documentation. |
| Ashby | [Public Job Posting API](https://developers.ashbyhq.com/docs/public-job-posting-api) returns currently published/listed postings and fields such as workplace type, team, and compensation when available. | Only public board postings are in scope. No universal numeric public GET quota was confirmed in the reviewed page. |

Before a large run, confirm terms of use, attribution requirements, request rate, caching, and any contact/approval requirements with each provider in writing. The current sequential connector delay is configurable and should remain conservative until those answers are available. Public board data is not a guarantee that a company exposes every internal or restricted vacancy.
