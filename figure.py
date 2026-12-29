"""JSON CLI for Figure Studio."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command",choices=["discover","inspect","run"])
    parser.add_argument("value",nargs="?")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf8")
    try:
        with redirect_stdout(sys.stderr):
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            import sci_figure_kit as kit
            if args.command=="discover":
                result = kit.discover(args.value)
            elif args.command=="inspect":
                result = kit.dispatch(dict(action="inspect",source=args.value))
            else:
                raw = sys.stdin.buffer.read() if args.value=="-" else Path(args.value).read_bytes()
                result = kit.dispatch(json.loads(raw.decode("utf-8-sig")))
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(error=type(exc).__name__,detail=str(exc)),ensure_ascii=False))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
