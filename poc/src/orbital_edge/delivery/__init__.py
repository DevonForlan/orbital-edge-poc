"""Event Delivery Service (Phase 6, design/09_DELIVERY_SERVICE.md).

Real HTTP webhook delivery of Event Objects to LOCAL endpoints only (a loopback
guard refuses any other host), with retries, idempotency, lifecycle tracking,
a hash-chained audit trail and workflow acknowledgment. Pre-validation software:
it is not connected to, and must not be connected to, any real emergency system.
"""
