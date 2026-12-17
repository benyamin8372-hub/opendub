# English-to-Persian translation adapter

OpenDub uses an OpenAI-compatible chat-completions endpoint for translation.
The default endpoint is a local service at `http://127.0.0.1:1234/v1` (for
example, a local model server). No API key is required for a local endpoint.
A remote compatible endpoint can be selected explicitly and authenticated with
an environment-provided key.

The adapter sends all subtitle texts in one request, requires one Persian
translation per input segment, and copies each original start/end timestamp
unchanged. It rejects malformed JSON or a response with a different number
of translations instead of silently shifting subtitle timing.

The model server and a suitable English-to-Persian-capable model must be
installed and running separately. OpenDub does not download model weights.
For a fully local workflow, keep the endpoint on loopback and use a local model.
