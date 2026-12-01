<!-- SPDX-License-Identifier: Apache-2.0 -->
# Legacy runtime library decision

**Lane E1** · [AI-1, AI-2, AI-5, AI-8, AI-9](../REQUIREMENTS.md#3-ai-native-os) · [D-001](../DECISIONS.md#d-001--license-open-core-apache-20)

Legacy will use a small Python loop in the gateway process and the local Ollama chat API. The loop owns the model request, the bounded tool rounds and the streamed answer. OneMind owns identity, read scope, audit, approvals and conversation storage.

| Option | Fit for E1 |
| --- | --- |
| **Pydantic AI** | The upstream [LICENSE](https://github.com/pydantic/pydantic-ai/blob/main/LICENSE) is MIT, which fits D-001. Its [Ollama provider](https://pydantic.dev/docs/ai/models/ollama/) supports local inference. Its [deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/) can suspend a model run pending approval, but OneMind already records requests, reviews and execution in the gateway. We would still have to integrate that lifecycle, OneMind scopes and audit, and the agent bus. |
| **Small Python loop** | Use the gateway's existing HTTP client with [Ollama's chat endpoint](https://docs.ollama.com/api/chat). This adds no dependency to license or ship. We own stream parsing, request limits and the tool-call tests, and keep the approval lifecycle in one place. |

Treat all model output and retrieved text as untrusted. Expose only selected gateway tools and validate their arguments on every call. Read permissions come from the signed-in person's scope. Every context read has an audit event. The model gets a gateway approval reference for a proposed write or physical action. A person must approve the latter at the time of execution, including in Omni. Conversation storage uses the built-in Legacy record type.

The configured endpoint must stay on the box. E1 has no cloud fallback. Test the loop with a fake model and an isolated broker, then record one small local-model run on the R530. Revisit the dependency if supporting multiple model APIs makes this loop harder to maintain than a provider library.
