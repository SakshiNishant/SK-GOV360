
import sys
import time
import logging
import subprocess
from pathlib import Path
from datetime import datetime


# --------------------------------------------------
# PROJECT CONFIGURATION
# --------------------------------------------------

ROOT_DIR = Path(__file__).resolve().parents[1]

LOG_DIR = ROOT_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "daily_audit_anchor.log"

VERIFY_SCRIPT = ROOT_DIR / "scripts" / "verify_audit_chain.py"
ANCHOR_SCRIPT = ROOT_DIR / "scripts" / "create_chained_drive_anchor.py"

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 60


# --------------------------------------------------
# LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8"
)


# --------------------------------------------------
# SCRIPT EXECUTION
# --------------------------------------------------

def run_script(script_path):

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )

    if result.stdout:
        print(result.stdout)

    if result.stderr:
        print(result.stderr)

    if result.returncode != 0:
        raise RuntimeError(
            f"Script failed: {script_path.name}"
        )

    return (result.stdout or "") + "\n" + (result.stderr or "")


# --------------------------------------------------
# DAILY AUDIT ANCHOR RUNNER
# --------------------------------------------------

def main():

    logging.info("Daily audit anchor job started.")

    print("\nSK-GOV360 DAILY AUDIT ANCHOR RUNNER")
    print("======================================")

    try:

        # STEP 1: Verify Audit Chain

        logging.info("Verifying audit chain.")

        print("\nSTEP 1: VERIFYING AUDIT CHAIN")

        verification_output = run_script(VERIFY_SCRIPT)

        if "Overall integrity: PASSED" not in verification_output:
            raise RuntimeError(
                "Audit chain verification did not pass."
            )

        logging.info("Audit chain verification PASSED.")

        print("AUDIT CHAIN: PASSED")

        # STEP 2: Create External Anchor

        print("\nSTEP 2: GOOGLE DRIVE EXTERNAL ANCHOR")

        for attempt in range(1, MAX_RETRIES + 1):

            try:

                logging.info(
                    "Anchor attempt %s of %s started.",
                    attempt,
                    MAX_RETRIES
                )

                output = run_script(ANCHOR_SCRIPT)

                # No new records: successful no-op

                if "Status: SUCCESS - NO NEW RECORDS" in output:

                    logging.info(
                        "No new audit records. Anchor skipped."
                    )

                    print("DAILY JOB STATUS: SUCCESS - NO NEW RECORDS")

                    return 0

                if "Status: SUCCESS - NO NEW HASHED RECORDS" in output:

                    logging.info(
                        "No new hashed records. Anchor skipped."
                    )

                    print(
                        "DAILY JOB STATUS: SUCCESS - NO NEW HASHED RECORDS"
                    )

                    return 0

                # All mandatory verification checks

                required_checks = [
                    "Drive Upload: SUCCESS",
                    "Drive Download: SUCCESS",
                    "Anchor Hash Verification: PASSED",
                    "HMAC Verification: PASSED",
                    "Overall Verification: PASSED",
                ]

                if all(check in output for check in required_checks):

                    logging.info(
                        "Drive upload and all verification checks PASSED."
                    )

                    print("\nDAILY JOB STATUS: SUCCESS - ANCHOR VERIFIED")

                    return 0

                if "Drive Upload: SUCCESS" in output:

                    raise RuntimeError(
                        "Anchor uploaded, but one or more verification checks failed."
                    )

                raise RuntimeError(
                    "Anchor process did not return the expected success status."
                )

            except Exception as error:

                logging.exception(
                    "Anchor attempt %s failed: %s",
                    attempt,
                    error
                )

                print(
                    f"\nANCHOR ATTEMPT {attempt} FAILED: {error}"
                )

                if attempt < MAX_RETRIES:

                    print(
                        f"Retrying after {RETRY_DELAY_SECONDS} seconds..."
                    )

                    time.sleep(RETRY_DELAY_SECONDS)

                else:

                    raise

    except Exception as error:

        logging.exception(
            "Daily audit anchor job FAILED: %s",
            error
        )

        print("\nDAILY JOB STATUS: FAILED")
        print("Error:", error)

        return 1

    finally:

        logging.info("Daily audit anchor job finished.")


# --------------------------------------------------
# APPLICATION ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    sys.exit(main())
