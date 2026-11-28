"""Fixed configuration constants for GreenDot."""

APP_NAME = "GreenDot"
MUTEX_NAME = "Local\\GreenDot_SingleInstance_Mutex"

ACTION_INTERVAL_SEC = 60.0
IDLE_THRESHOLD_SEC = 55.0
MIN_WAIT_SEC = 5.0
JIGGLE_DELAY_SEC = 0.01

DEFAULT_PREVENT_SLEEP = True

LOG_FILE_NAME = "app.log"
LOG_MAX_BYTES = 262_144  # 256 KB
LOG_BACKUP_COUNT = 1
