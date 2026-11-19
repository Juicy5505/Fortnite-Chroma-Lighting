"""Read-only check of this renderer's Chroma Apps switch.

Synapse can switch an app off through its own Chroma Apps page (the SDK server
logs "EVENT_NAME_APP called from Enable(FALSE)"). The SDK then keeps accepting
frames with return code 0 while never granting access, so the keyboard stays on
the Studio effect with no error anywhere. This module only reads the flags and
explains the state; it never re-enables the app behind the user's back.
"""
import os
import sys

APPS = r'SOFTWARE\WOW6432Node\Razer Chroma SDK\Apps'


def registry_value(path, name):
    """Read one HKLM value; raises OSError when the key or value is missing."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        return winreg.QueryValueEx(key, name)[0]


def read_flags(executable=None, read=registry_value):
    executable = executable or os.path.basename(sys.executable) or 'pythonw.exe'
    result = {'executable': executable, 'global': None, 'app': None, 'registered': False}
    try:
        result['global'] = int(read(APPS, 'Enable'))
    except (OSError, ImportError, ValueError, TypeError):
        return result
    try:
        result['app'] = int(read(APPS + '\\' + executable, 'Enable'))
        result['registered'] = True
    except (OSError, ValueError, TypeError):
        pass
    return result


def problem(flags):
    """Return a short user-facing explanation, or None when nothing blocks output."""
    if flags.get('global') == 0:
        return 'Synapse has Chroma Apps switched off; turn on Chroma > Apps in Synapse.'
    if flags.get('registered') and flags.get('app') == 0:
        return ('Synapse has "Fortnite Chroma Custom Lighting" switched off in Chroma Apps; '
                'switch it back on (frames are accepted but not shown).')
    return None
