# FastAPI contract

Extends Python. Applies to HTTP APIs built with FastAPI.

- HTTP APIs use FastAPI and async handlers. Handlers parse, delegate and return.
    Business logic lives in an injected service.
- Declare response_model explicitly. Services raise domain errors, and only the
    HTTP boundary maps them to HTTPException/status codes.
- FastAPI Depends is the explicit exception to constructor-only injection. Keep
    framework-specific injection at the API boundary.
- Do not perform blocking I/O in an async handler without an explicit bridge.
- Test request validation, responses and error mapping through the public API.
    Keep external services isolated using the applicable service-testing
    mechanism.
