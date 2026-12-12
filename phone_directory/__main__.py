"""Allow ``python -m phone_directory``."""

from phone_directory.app import main

if __name__ == "__main__":
    raise SystemExit(main())
