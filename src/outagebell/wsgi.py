from outagebell.server import create_app_or_exit, load_config_or_exit, start_scheduler
from outagebell.translation import detect_system_language

language = detect_system_language()
config = load_config_or_exit(language)
application = create_app_or_exit(config, language)
start_scheduler(config)
