"""The language of the messages the server shows: English or Russian.

The interface names it in the X-Rewave-Lang header of every API request.
A context variable carries it through the request, and a background job
takes the language of the request that started it. Each message keeps its
Russian and English text side by side where it is written: tr("…", "…").
"""
from contextlib import contextmanager
from contextvars import ContextVar


LANGUAGE_HEADER = "X-Rewave-Lang"
LANGUAGES = ("en", "ru")
DEFAULT_LANGUAGE = "en"

_language = ContextVar("rewave_language", default=DEFAULT_LANGUAGE)


def resolve_language(value):
    """A supported language code; English for a missing or unknown one."""
    code = value.strip().lower() if isinstance(value, str) else ""
    return code if code in LANGUAGES else DEFAULT_LANGUAGE


def current_language():
    return _language.get()


@contextmanager
def use_language(value):
    """Speak this language until the block ends."""
    token = _language.set(resolve_language(value))
    try:
        yield
    finally:
        _language.reset(token)


def tr(ru, en, **params):
    """The text in the current language, with any {params} filled in."""
    text = ru if _language.get() == "ru" else en
    return text.format(**params) if params else text
