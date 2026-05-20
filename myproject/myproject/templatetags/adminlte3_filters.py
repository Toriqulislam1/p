from django import template

register = template.Library()


@register.filter(name='length_is')
def length_is(value, arg):
    """Return True if the length of ``value`` equals ``arg`` (int or string).

    This filter is provided for compatibility with templates that expect
    ``length_is`` (some adminlte3_theme templates use it without loading
    custom tags). If `value` has no length, returns False.
    """
    try:
        return len(value) == int(arg)
    except Exception:
        return False
