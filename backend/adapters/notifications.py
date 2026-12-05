"""Local structured domain-event logs, emitted only after database commit."""

import json
import logging

logger = logging.getLogger("cha_bagan.audit")


class StructuredLogNotification:
    def notify(self, event):
        logger.info(
            json.dumps(
                {"event": "domain_event", **event}, default=str, ensure_ascii=False
            )
        )
