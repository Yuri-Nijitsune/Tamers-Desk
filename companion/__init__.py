VERSION = '1.1.2-beta'
DISPLAY_VERSION = 'Beta v1.1.2'
APP_NAME = 'Tamers Desk'
APP_SLUG = 'TamersDesk'
FILE_PREFIX = 'Tamers_Desk'


def window_title(section=None):
    return f'{APP_NAME} – {section}' if section else APP_NAME
