cat > core/config.py <<'PY'
AOD_CONFIG = {
    "mode": "free-first",          # free-first | auto | paid-only
    "confirm_actions": True,
    "chatty_enabled": True,        # GPT (Nova)
    "gemmy_enabled": True,         # Gemini (Orion)
    "max_retries": 1,
}
