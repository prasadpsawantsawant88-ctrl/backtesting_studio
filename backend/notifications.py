"""Notifications for monitored strategies. Every alert is stored once (a dedupe key per event) and then handed to each
delivery channel. Only the in-app channel exists today; an email or Telegram channel is one more class with a
`deliver(note)` method added to CHANNELS, with its settings read from environment variables (never committed)."""
import logging

from . import database

log = logging.getLogger("backtesting_studio.notifications")


class InAppChannel:
    """The notification centre in the app reads the stored rows; nothing else to do."""
    name = "in_app"

    def deliver(self, note):
        return True


CHANNELS = [InAppChannel()]


def notify(monitor_id, kind, title, body, price, bar_time, dedupe_key):
    """Store and deliver one alert. Returns the notification id, or None if this event was already notified."""
    nid = database.notification_add(monitor_id, kind, title, body, price, bar_time, dedupe_key)
    if nid is None:
        return None
    note = {"id": nid, "monitor_id": monitor_id, "kind": kind, "title": title, "body": body, "price": price, "bar_time": bar_time}
    for ch in CHANNELS:
        try:
            ch.deliver(note)
        except Exception as exc:          # a failing channel must never block evaluation or the other channels
            log.warning("Notification channel %s failed: %s", getattr(ch, "name", ch), exc)
    return nid
