"""
Simple scheduler wrapper that runs the transcript fetcher daily.
Requires `schedule` package (`pip install schedule`).
"""

import time
import subprocess
import argparse

# time when to run each day (24h format)
RUN_HOUR = 3
RUN_MINUTE = 0

COMMAND = [
    "python", "src/fetch_innertube.py", "--config", "config/channels.json"
]

# additional options will be appended at runtime


def job():
    print(f"[{time.ctime()}] Running transcript fetcher...")
    subprocess.run(COMMAND)
    print(f"[{time.ctime()}] Done.")


def main():
    import schedule
    parser = argparse.ArgumentParser(description="Simple scheduler for transcript fetcher")
    parser.add_argument('--proxy', '-p', help='Path to proxy list file to append to fetcher command')
    parser.add_argument('--config', '-c', help='Path to channel config JSON (overrides default)')
    parser.add_argument('--delay', '-d', type=float, help='Minimum delay between requests for fetcher')
    args = parser.parse_args()

    if args.proxy:
        COMMAND.extend(["--proxy", args.proxy])
    if args.config:
        # replace existing config arg or add
        if "--config" in COMMAND:
            idx = COMMAND.index("--config")
            COMMAND[idx+1] = args.config
        else:
            COMMAND.extend(["--config", args.config])
    if args.delay:
        COMMAND.extend(["--delay", str(args.delay)])

    schedule_time = f"{RUN_HOUR:02d}:{RUN_MINUTE:02d}"
    schedule.every().day.at(schedule_time).do(job)
    print(f"Scheduled daily job at {schedule_time}")

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
