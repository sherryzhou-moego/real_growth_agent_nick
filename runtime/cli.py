"""The single CLI. Each build piece adds one `_add_<command>` function and lists it in COMMANDS."""
import argparse

from core.shop import DEFAULT_SHOP, load_shop


def _add_snapshot(sub):
    p = sub.add_parser("snapshot", help="pull the shop's tables from Redshift into data/snapshot.sqlite")
    p.add_argument("--only", help="comma-separated table names to refresh; the rest of the snapshot is kept")
    p.add_argument("--list", action="store_true", help="list the snapshot tables and exit")
    p.add_argument("--resume", action="store_true", help="after a failed run: keep the tables already pulled, pull the rest")

    def run(args):
        from core import snapshot
        if args.list:
            return snapshot.list_tables()
        only = [t.strip() for t in args.only.split(",")] if args.only else None
        return snapshot.run(load_shop(args.shop), only=only, resume=args.resume)

    p.set_defaults(func=run)


def _add_check(sub):
    p = sub.add_parser("check", help="compare the snapshot with the numbers in the data inventory")

    def run(args):
        from core import check
        return check.run(load_shop(args.shop))

    p.set_defaults(func=run)


def _add_leads(sub):
    p = sub.add_parser("leads", help="new-lead follow-up. Piece 1: --monitor (funnel and open leads, from the snapshot)")
    p.add_argument("--monitor", action="store_true", help="step 1 only: print the funnel and write data/<shop>/leads.json")
    p.add_argument("--all", action="store_true", help="list every lead that has not booked, not only the ones worked on")
    p.add_argument("--quiet", action="store_true", help="write leads.json without printing the tables")

    def run(args):
        if not args.monitor:
            raise SystemExit("Only step 1 exists so far. Run: python -m runtime leads --monitor")
        from core import leads
        return leads.monitor(load_shop(args.shop), show_all=args.all, quiet=args.quiet)

    p.set_defaults(func=run)


def _add_serve(sub):
    p = sub.add_parser("serve", help="the local page: rebuild data/<shop>/state.json and serve web/ on 127.0.0.1")
    p.add_argument("--port", type=int, default=8775, help="port on 127.0.0.1 (default: %(default)s)")
    p.add_argument("--no-rebuild", action="store_true", help="serve the state.json that is already there")

    def run(args):
        from core import serve
        return serve.run(load_shop(args.shop), port=args.port, rebuild=not args.no_rebuild)

    p.set_defaults(func=run)


def _add_plan(sub):
    p = sub.add_parser("plan", help="new-lead follow-up: queue a draft for every lead that is due a playbook step; "
                                    "print what was queued and what each guardrail blocked. Nothing is sent")
    p.add_argument("--dry-run", action="store_true", help="show what would be queued; write nothing")

    def run(args):
        from core import planner
        return planner.run(load_shop(args.shop), dry_run=args.dry_run)

    p.set_defaults(func=run)


COMMANDS = [_add_snapshot, _add_check, _add_leads, _add_plan, _add_serve]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m runtime", description="Self-built Growth Agent (test only; it never sends anything).")
    parser.add_argument("--shop", default=DEFAULT_SHOP, help="folder name under shops/ (default: %(default)s)")
    sub = parser.add_subparsers(dest="command", required=True)
    for add in COMMANDS:
        add(sub)
    args = parser.parse_args(argv)
    return args.func(args) or 0
