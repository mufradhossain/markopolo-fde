"""Clean the client's order export and write the report about it.

    python -m cleaning.run

The rules live in `app/cleaning.py`, because the service needs the same rules at
run time. This package only reads the export, applies them and writes the report,
the clean file and the change log. It is not part of the service's container image.
"""
