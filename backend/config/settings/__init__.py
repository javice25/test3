import os


# Preserve ``config.settings`` as the local-development default without
# eagerly importing base when Django is loading a dedicated settings module.
# Eager import would evaluate deployment settings before staging.py can lock
# its safety-critical environment values.
if os.getenv("DJANGO_SETTINGS_MODULE", "config.settings") == "config.settings":
    from .base import *  # noqa: F401,F403
