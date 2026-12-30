"""JSON CLI for Figure Studio."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command",choices=["discover","inspect","run","live","watch"])
    parser.add_argument("value",nargs="?")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf8")
    try:
        if args.command=="watch":
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            import sci_figure_kit as kit
            for state in kit.watch(seconds=int(args.value or 60)):
                print(json.dumps(state,ensure_ascii=False,allow_nan=False),flush=True)
            return 0
        with redirect_stdout(sys.stderr):
            sys.path.insert(0,str(Path(__file__).resolve().parent))
            import sci_figure_kit as kit
            if args.command=="discover":
                result = kit.discover(args.value)
            elif args.command=="live" and args.value in (None,"state"):
                result = kit.live()
            elif args.command=="inspect":
                result = kit.dispatch(dict(action="inspect",source=args.value))
            else:
                raw = sys.stdin.buffer.read() if args.value=="-" else Path(args.value).read_bytes()
                request = json.loads(raw.decode("utf-8-sig"))
                result = kit.live(request) if args.command=="live" else kit.dispatch(request)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(error=type(exc).__name__,detail=str(exc)),ensure_ascii=False))
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
