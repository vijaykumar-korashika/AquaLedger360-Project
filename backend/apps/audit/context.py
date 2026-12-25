from contextvars import ContextVar

_actor = ContextVar("audit_actor", default=None)
_ip = ContextVar("audit_ip", default=None)


def set_actor(user):
    return _actor.set(user)


def get_actor():
    return _actor.get()


def set_ip(ip_address):
    return _ip.set(ip_address)


def get_ip():
    return _ip.get()