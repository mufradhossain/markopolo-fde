"""Allow `python -m cleaning` as a short form of `python -m cleaning.run`."""

from cleaning.run import main

raise SystemExit(main())
