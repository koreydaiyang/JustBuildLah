"""Project rule: Google is the only AI provider. These checks fail the build if another
provider's SDK, endpoint or a hardcoded model ID creeps into the backend."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = sorted((ROOT / "app").rglob("*.py"))

OTHER_PROVIDERS = (
    "openai", "anthropic", "claude", "cohere", "mistral", "groq", "replicate", "together", "huggingface",
    "transformers", "langchain", "litellm", "ollama", "elevenlabs", "azure", "bedrock", "boto3", "deepseek",
    "dashscope", "qianfan", "zhipu", "stability",
)


def test_requirements_list_only_google_ai_packages():
    packages = {
        re.split(r"[=<>!~\[ ]", line.strip(), maxsplit=1)[0].lower()
        for line in (ROOT / "requirements.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert "google-genai" in packages and "google-cloud-storage" in packages
    for package in packages:
        assert not any(name in package for name in OTHER_PROVIDERS), package
    assert "google-generativeai" not in packages  # the deprecated SDK; google-genai is the official one


def test_backend_source_imports_no_other_ai_provider():
    assert SOURCES
    for path in SOURCES:
        text = path.read_text()
        for line in text.splitlines():
            if re.match(r"\s*(import|from)\s", line):
                assert not any(re.search(rf"\b{name}\b", line.lower()) for name in OTHER_PROVIDERS), f"{path.name}: {line}"
        hosts = set(re.findall(r"https?://([A-Za-z0-9.-]+)", text))
        assert hosts <= {"www.w3.org"}, f"{path.name} names an external host: {hosts}"


def test_google_sdk_is_only_touched_by_the_adapter_and_storage():
    for path in SOURCES:
        text = path.read_text()
        if "from google import genai" in text or "google.genai" in text:
            assert path.name == "ai.py", f"{path.name} calls Google AI directly instead of app/shared/ai.py"
        if "google.cloud" in text:
            assert path.name == "store.py", f"{path.name} touches Cloud Storage directly"


def test_no_model_id_is_hardcoded():
    pattern = re.compile(r"\b(?:(?:gemini|imagen|veo|lyria|gemma)-\d|nano-banana)", re.IGNORECASE)
    for path in [*SOURCES, ROOT / ".env.example", ROOT / "Dockerfile"]:
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            assert not pattern.search(line), f"{path.name}:{number} hardcodes a model ID: {line.strip()}"
    env = (ROOT / ".env.example").read_text()
    for variable in ("GEMINI_API_KEY", "TEXT_MODEL", "IMAGE_MODEL", "TTS_MODEL"):
        assert re.search(rf"^{variable}=$", env, re.MULTILINE), f"{variable} must be blank in .env.example"
