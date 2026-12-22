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
    p.add_argument("--by-source", action="store_true", help="with --monitor: print the channel table instead (leads, booked and "
                                                            "rates per source, then per web source)")
    p.add_argument("--signals", action="store_true", help="the history table: booking rates per signal over the leads that had "
                                                          "not booked after one hour. Code only; writes nothing")

    p.add_argument("--priority", action="store_true", help="open leads per priority band and per matched rule, and the leads "
                                                           "outside the ranking. Counts only; writes nothing")

    def run(args):
        from core import leads
        if args.signals:
            return leads.print_signals(load_shop(args.shop))
        if args.priority and not (args.monitor or args.by_source):
            from core import priority
            return priority.print_bands(load_shop(args.shop))
        if not (args.monitor or args.by_source):
            raise SystemExit("Run: python -m runtime leads --monitor   (or --monitor --by-source, --signals, --priority)")
        return leads.monitor(load_shop(args.shop), show_all=args.all, quiet=args.quiet, by_source=args.by_source)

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


def _add_slots(sub):
    p = sub.add_parser("slots", help="open first-visit times computed from the snapshot, and the backtest. "
                                     "--book makes a local test booking; nothing is written to MoeGo")
    p.add_argument("--days", type=int, default=14, help="days ahead, 1 to 14 (default: %(default)s)")
    p.add_argument("--service", help="a service key of services.yaml (default: rules.yaml booking.list_service)")
    p.add_argument("--book", metavar="STAFF_ID@YYYY-MM-DDTHH:MM", help="make a local test booking of that open time "
                                                                       "(origin typed, never real)")
    p.add_argument("--lead", type=int, metavar="CUSTOMER_ID", help="with --book: the lead the test booking is for")
    p.add_argument("--cancel", type=int, metavar="BOOKING_ID", help="cancel a local booking")

    def run(args):
        from core import bookings, slots
        shop = load_shop(args.shop)
        if args.book or args.cancel is not None:
            try:
                if args.cancel is not None:
                    done = bookings.cancel(shop, args.cancel)
                else:
                    from datetime import datetime
                    from core import content
                    try:
                        staff, when = args.book.split("@", 1)
                        staff, when = int(staff), datetime.strptime(when, "%Y-%m-%dT%H:%M")
                    except ValueError:
                        raise SystemExit("--book takes STAFF_ID@YYYY-MM-DDTHH:MM, for example 123@2026-12-23T10:00")
                    service = args.service or slots.booking_rules(content.load(shop).rules)["list_service"]
                    done = bookings.book(shop, staff, when.strftime("%Y-%m-%d"), when.hour * 60 + when.minute, service,
                                         customer_id=args.lead, origin="typed", source="test booking, command line")
            except bookings.Refused as err:
                raise SystemExit(err.message)
            b = done["booking"]
            print(f"Booking {b['id']}: {b['status']}, origin {b['origin']}, staff {b['staff_id']}, {b['day']} "
                  f"{slots.hhmm(b['start_min'])} to {slots.hhmm(b['end_min'])}, {b['service_key']}"
                  f"{'' if b['slot_verified'] else ', slot unverified'}. Local row only; nothing is written to MoeGo.")
            return 0
        return slots.run(shop, days=args.days, service_key=args.service)

    p.set_defaults(func=run)


def _add_write(sub):
    p = sub.add_parser("write", help="the model writes the waiting drafts that still have the placeholder wording, and "
                                     "rewrites the ones you commented on. Needs the API key saved in the page. Nothing is sent")
    p.add_argument("--dry-run", action="store_true", help="build each request and run the outgoing check; call nothing, write nothing")
    p.add_argument("--limit", type=int, help="at most this many drafts")

    def run(args):
        from core import writer
        return writer.run(load_shop(args.shop), dry_run=args.dry_run, limit=args.limit)

    p.set_defaults(func=run)


def _add_tags(sub):
    p = sub.add_parser("tags", help="lead tags. No option: where things stand (counts). --propose: the model proposes a tag "
                                    "list from 200 threads. --run: the model tags the leads. Local rows only")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--propose", action="store_true", help="read 200 sampled threads and write shops/<shop>/tags.yaml for you to edit")
    g.add_argument("--approve", action="store_true", help="mark the tag list in tags.yaml as approved, so --run may use it")
    g.add_argument("--run", action="store_true", help="tag every lead in the snapshot (leads only), one call per lead with messages")
    g.add_argument("--review", action="store_true", help="write data/<shop>/tags-review.html: 30 tagged leads for you to check")
    g.add_argument("--accept", metavar="KEY", help="accept a new tag the tagger proposed: it joins the list and its leads")
    g.add_argument("--decline", metavar="KEY", help="decline a new tag the tagger proposed")
    p.add_argument("--dry-run", action="store_true", help="with --propose or --run: build the requests and run the outgoing "
                                                          "check; call nothing, write nothing")
    p.add_argument("--again", action="store_true", help="--propose: replace an approved list. --run: tag leads that already have tags again")
    p.add_argument("--limit", type=int, help="with --run: at most this many model calls")

    def run(args):
        from core import tags
        shop = load_shop(args.shop)
        if args.propose:
            return tags.propose(shop, dry_run=args.dry_run, again=args.again)
        if args.approve:
            return tags.approve(shop)
        if args.run:
            return tags.run(shop, dry_run=args.dry_run, again=args.again, limit=args.limit)
        if args.review:
            return tags.review(shop)
        if args.accept or args.decline:
            return tags.decide(shop, args.accept or args.decline, accept=bool(args.accept))
        return tags.status(shop)

    p.set_defaults(func=run)


def _add_simulate(sub):
    p = sub.add_parser("simulate", help="conversations with simulated customers: about 20 of the task's leads, each played on its "
                                        "own clock until it books, declines, opts out, is handed off or goes quiet. Needs the API "
                                        "key. Nobody is contacted: every message is a local row")
    p.add_argument("--auto-approve", action="store_true", help="approve each waiting timed message for the simulation, so a full "
                                                               "run finishes unattended (recorded as the simulation's, not yours)")
    p.add_argument("--reset", action="store_true", help="put the simulation back to its start: conversations, simulated bookings, "
                                                        "opt-outs, hand-offs and tags go; your own actions, real tags and the model log stay")
    p.add_argument("--limit", type=int, help="play at most this many leads in this run")
    p.add_argument("--attitude", metavar="KEY", help="play only the leads with this attitude (a key of attitudes.yaml)")
    p.add_argument("--dry-run", action="store_true", help="show which leads would be simulated, as counts; call nothing, write nothing")

    def run(args):
        from core import simulator
        shop = load_shop(args.shop)
        if args.reset:
            return simulator.reset(shop)
        return simulator.run(shop, auto_approve=args.auto_approve, limit=args.limit, attitude=args.attitude, dry_run=args.dry_run)

    p.set_defaults(func=run)


def _add_ask(sub):
    p = sub.add_parser("ask", help="the Ask panel from the command line: ask as the shop's owner and get an answer from the data "
                                   "(needs the API key). Leads are printed as tokens, never names. Nothing is sent to a customer")
    p.add_argument("question", nargs="?", help="the question, in quotes")
    p.add_argument("--tools", action="store_true", help="print what the read tools return (counts and tokens); call nothing")
    p.add_argument("--dry-run", action="store_true", help="build the request and run the outgoing check; call nothing, write nothing")

    def run(args):
        from core import ask
        if not args.question and not args.tools and not args.dry_run:
            p.error("give a question, or --tools, or --dry-run")
        return ask.run(load_shop(args.shop), question=args.question, dry_run=args.dry_run, show_tools=args.tools)

    p.set_defaults(func=run)


COMMANDS = [_add_snapshot, _add_check, _add_leads, _add_plan, _add_write, _add_tags, _add_slots, _add_simulate, _add_ask, _add_serve]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m runtime", description="Self-built Growth Agent (test only; it never sends anything).")
    parser.add_argument("--shop", default=DEFAULT_SHOP, help="folder name under shops/ (default: %(default)s)")
    sub = parser.add_subparsers(dest="command", required=True)
    for add in COMMANDS:
        add(sub)
    args = parser.parse_args(argv)
    return args.func(args) or 0
