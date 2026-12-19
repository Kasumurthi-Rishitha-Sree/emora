"""Centralised configuration. Every setting comes from environment variables
(or a local .env file); nothing secret is hard-coded."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    environment: str = Field("development", alias="ENVIRONMENT")
    app_name: str = "EMORA"
    public_app_url: str = Field("http://localhost:3000", alias="PUBLIC_APP_URL")
    public_api_url: str = Field("http://localhost:8000", alias="PUBLIC_API_URL")
    cors_origins: str = Field("http://localhost:3000,http://127.0.0.1:3000,https://localhost,capacitor://localhost", alias="CORS_ORIGINS")

    # --- Database ---
    database_url: str = Field("sqlite:///./emora.db", alias="DATABASE_URL")

    # --- Auth ---
    jwt_secret: str = Field("dev-only-insecure-secret-change-me-in-env", alias="JWT_SECRET")
    jwt_expire_minutes: int = Field(60 * 24, alias="JWT_EXPIRE_MINUTES")

    # --- Gemini ---
    gemini_api_key: str | None = Field(None, alias="GEMINI_API_KEY")
    gemini_model: str = Field("gemini-3.8-flash", alias="GEMINI_MODEL")
    # Tried in order when the main model is overloaded or unavailable. Comma-separated; empty = none.
    gemini_fallback_models: str = Field("gemini-3.5-flash,gemini-3.5-flash-lite", alias="GEMINI_FALLBACK_MODELS")
    gemini_timeout_seconds: float = Field(30.0, alias="GEMINI_TIMEOUT_SECONDS")
    # The companion chat uses a fast model (speed matters more than depth in conversation).
    gemini_chat_model: str = Field("gemini-3.5-flash-lite", alias="GEMINI_CHAT_MODEL")
    gemini_chat_fallback_models: str = Field("gemini-3.1-flash-lite,gemini-3.5-flash", alias="GEMINI_CHAT_FALLBACK_MODELS")
    # A conversation should not hang: give up on a model after this long and try the next one.
    gemini_chat_timeout_seconds: float = Field(12.0, alias="GEMINI_CHAT_TIMEOUT_SECONDS")
    # How much internal reasoning the companion uses: minimal | low | medium | high. Lower = faster replies.
    gemini_chat_thinking: str = Field("low", alias="GEMINI_CHAT_THINKING")
    gemini_voice_thinking: str = Field("minimal", alias="GEMINI_VOICE_THINKING")
    # Optional: route Gemini calls through a proxy / local test double. Leave empty in production.
    gemini_base_url: str | None = Field(None, alias="GEMINI_BASE_URL")
    # When every model is busy, answer with a short labelled standard reply instead of an error.
    chat_offline_fallback: bool = Field(True, alias="CHAT_OFFLINE_FALLBACK")
    # ElevenLabs voice agent (optional). The key stays on the server; the browser only gets a short-lived signed URL.
    elevenlabs_api_key: str | None = Field(None, alias="ELEVENLABS_API_KEY")
    elevenlabs_agent_id: str | None = Field(None, alias="ELEVENLABS_AGENT_ID")
    # Turn on only after enabling "overrides" for prompt, first message and language in the agent's Security settings.
    elevenlabs_overrides: bool = Field(False, alias="ELEVENLABS_OVERRIDES")
    elevenlabs_base_url: str = Field("https://api.elevenlabs.io", alias="ELEVENLABS_BASE_URL")  # tests only

    # --- Email ---
    # one of: brevo | resend | smtp | console | none
    email_provider: str = Field("none", alias="EMAIL_PROVIDER")
    email_from: str | None = Field(None, alias="EMAIL_FROM")
    resend_api_key: str | None = Field(None, alias="RESEND_API_KEY")
    brevo_api_key: str | None = Field(None, alias="BREVO_API_KEY")
    smtp_host: str | None = Field(None, alias="SMTP_HOST")
    smtp_port: int = Field(587, alias="SMTP_PORT")
    smtp_username: str | None = Field(None, alias="SMTP_USERNAME")
    smtp_password: str | None = Field(None, alias="SMTP_PASSWORD")
    smtp_use_tls: bool = Field(True, alias="SMTP_USE_TLS")
    email_timeout_seconds: float = Field(15.0, alias="EMAIL_TIMEOUT_SECONDS")
    sos_max_attempts: int = Field(3, alias="SOS_MAX_ATTEMPTS")

    # --- ML models ---
    face_model_enabled: bool = Field(True, alias="FACE_MODEL_ENABLED")
    # Demo only: keep face-frame thumbnails and measurements on THIS computer for the Face Analysis Lab
    # (http://localhost:8000/face-lab). Off by default; never enable on a shared server.
    face_lab: bool = Field(False, alias="FACE_LAB")
    # Run the face model in the user's browser (video never leaves the device). Falls back to the server
    # automatically if the browser model files are missing. Off while the Face Lab is on (it needs the frames).
    face_in_browser: bool = Field(True, alias="FACE_IN_BROWSER")
    # periodic jobs inside the app (meetup "home safe" checks); tests turn this off
    background_watchers: bool = Field(True, alias="BACKGROUND_WATCHERS")
    face_lab_dir: str = Field("face_lab_data", alias="FACE_LAB_DIR")
    face_model_name: str = Field("trpakov/vit-face-expression", alias="FACE_MODEL_NAME")
    transcription_enabled: bool = Field(True, alias="TRANSCRIPTION_ENABLED")
    whisper_model_size: str = Field("base", alias="WHISPER_MODEL_SIZE")
    # Python import path "package.module:factory" returning a model adapter.
    # Empty = model not available (no predictions are produced).
    voice_emotion_adapter: str | None = Field(None, alias="VOICE_EMOTION_ADAPTER")
    stress_evaluator_adapter: str | None = Field(None, alias="STRESS_EVALUATOR_ADAPTER")
    voice_model_dir: str | None = Field(None, alias="VOICE_MODEL_DIR")

    # --- Maps / support discovery ---
    overpass_url: str = Field("https://overpass-api.de/api/interpreter", alias="OVERPASS_URL")
    # Mirrors tried in order when one is overloaded (comma-separated).
    overpass_urls: str | None = Field(
        "https://overpass-api.de/api/interpreter,https://maps.mail.ru/osm/tools/overpass/api/interpreter,"
        "https://overpass.kumi.systems/api/interpreter", alias="OVERPASS_URLS")
    nominatim_url: str = Field("https://nominatim.openstreetmap.org/search", alias="NOMINATIM_URL")
    support_search_timeout_seconds: float = Field(15.0, alias="SUPPORT_SEARCH_TIMEOUT_SECONDS")

    # --- Privacy ---
    location_retention_days: int = Field(30, alias="LOCATION_RETENTION_DAYS")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
