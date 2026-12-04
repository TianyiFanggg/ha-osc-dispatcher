"""Constants for OSC Dispatcher."""

DOMAIN = "osc_dispatcher"
NAME = "OSC Dispatcher"
DEFAULT_PORT = 9000
DEFAULT_COOLDOWN_MS = 300
MAX_PACKET_BYTES = 8192
MAX_MESSAGES_PER_PACKET = 64
MAX_TRIGGERS = 128
HISTORY_SIZE = 30
EVENT_TRIGGER = "osc_dispatcher_triggered"
MATCH_MODES = ["any", "positive", "equals"]
