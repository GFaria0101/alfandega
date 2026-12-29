"""Inspect or replay the dead-letter queue: python -m alfandega.dlq list|replay"""

import sys

from . import broker
from .config import Settings


def drain(channel, replay: bool) -> int:
    """Go through the messages present at the start, so a message that fails again is not looped forever."""
    count = channel.queue_declare(broker.DEAD_QUEUE, passive=True).method.message_count
    seen = []
    for _ in range(count):
        method, properties, body = channel.basic_get(broker.DEAD_QUEUE)
        if method is None:
            break
        print(body.decode(errors="replace"))
        if replay:
            channel.basic_publish(broker.EXCHANGE, broker.ROUTING_KEY, body, properties, mandatory=True)
            channel.basic_ack(method.delivery_tag)
        seen.append(method.delivery_tag)
    if seen and not replay:
        channel.basic_nack(seen[-1], multiple=True, requeue=True)
    return len(seen)


def main() -> None:
    if sys.argv[1:] not in (["list"], ["replay"]):
        raise SystemExit(__doc__)
    connection = broker.connect(Settings())
    channel = connection.channel()
    channel.confirm_delivery()
    broker.declare(channel)
    count = drain(channel, replay=sys.argv[1] == "replay")
    print(f"{count} message(s) {'replayed' if sys.argv[1] == 'replay' else 'waiting'}", file=sys.stderr)
    connection.close()


if __name__ == "__main__":
    main()
