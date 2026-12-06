# Minimal image used by the opt-in Docker integration tests.
# It intentionally contains only Python and pytest. HELIX mounts the skill and
# hidden tests from the host; the image contains no project code or secrets.
FROM python:3.12-slim

RUN python -m pip install --no-cache-dir "pytest>=8,<9" \
    && mkdir -p /skill

WORKDIR /skill
USER 65534:65534
