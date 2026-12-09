VERSION = '1.0.5.4-beta'
DISPLAY_VERSION = 'Beta v1.0.5.4'
APP_NAME = 'Tamers Desk'
APP_SLUG = 'TamersDesk'
FILE_PREFIX = 'Tamers_Desk'


def window_title(section=None):
    return f'{APP_NAME} – {section}' if section else APP_NAME
