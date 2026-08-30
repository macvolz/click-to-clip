"""Click to Clip — AI provider layer.

Every AI capability (transcription, translation, highlights, vision) is a
small provider interface with a registry. Providers are selected from
environment configuration (see .env.example). The default configuration is
fully local and offline-capable; API providers are optional upgrades.
"""
