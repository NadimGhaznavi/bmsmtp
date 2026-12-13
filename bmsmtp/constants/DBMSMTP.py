from typing import Final


class DBMSMTP:
    VERSION: Final[str] = "0.0.0"
    CMDB_TYPE: Final[str] = "application"
    CMDB_SUBTYPE: Final[str] = "Application"
    CMDB_SUPPLIER: Final[str] = "Nadim-Daniel"
    CMDB_CODENAME: Final[str] = "Initial development"
    CMDB_COMPONENTS = ()
    CMDB_DATABASES = ()
    # Declare every owned listener; runtime defaults must use these bindings.
    CMDB_NETWORK: Final[tuple[tuple[str, str, int], ...]] = (("smtps", "0.0.0.0", 2465),)
    BASE_DIR: Final[str] = "/opt/prod/bmsmtp"
