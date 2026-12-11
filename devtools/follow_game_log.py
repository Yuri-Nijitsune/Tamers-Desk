"""Read historical bootstrap separately, then follow new lines. No uploads."""
import argparse
import json
from pathlib import Path
import time
from companion.log_reader import LogReader


from companion.log_monitor import FileFollower, default_path


def output(reader):
    print(json.dumps(reader.snapshot(), ensure_ascii=True), flush=True)


def follow(path, reader, interval=.25):
    follower=FileFollower(path,reader)
    last_baseline=None
    try:
        while True:
            updates=follower.poll()
            baseline=follower.baseline
            if baseline is not None and baseline is not last_baseline:
                print(json.dumps({'source':'local_game_log','observation_mode':'historical_bootstrap','baseline':baseline},ensure_ascii=True),flush=True)
            last_baseline=baseline
            for snapshot in updates:print(json.dumps(snapshot,ensure_ascii=True),flush=True)
            time.sleep(interval)
    finally:follower.close()


def main():
    p=argparse.ArgumentParser(description='Tamers Desk local log reader preview')
    p.add_argument('--path',type=Path,default=default_path())
    p.add_argument('--replay',action='store_true',help='Historical data, not a live session')
    args=p.parse_args();reader=LogReader(historical=args.replay)
    if args.replay:
        with args.path.open(encoding='utf-8-sig',errors='replace') as f:
            for line in f:
                if reader.feed(line):output(reader)
    else:
        try:follow(args.path,reader)
        except KeyboardInterrupt:return

if __name__=='__main__':main()
