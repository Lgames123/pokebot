import threading
import time
from utils.healing import healing_loop

if __name__ == "__main__":
    print("[Test] Starting healing test. Press ESC to stop.")
    threading.Thread(target=healing_loop, daemon=True).start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("[Test] Interrupted manually.")
